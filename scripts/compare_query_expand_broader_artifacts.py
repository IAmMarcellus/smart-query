#!/usr/bin/env python3
import argparse
import difflib
import hashlib
import json
import os
import pathlib
import re
import sys
from collections import Counter
from typing import Any, Iterable


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest_value(value: Any) -> str:
    return sha256_text(canonical_json(value))


def read_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_text_if_exists(path: pathlib.Path) -> str | None:
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")


def read_json_if_exists(path: pathlib.Path) -> Any:
    if not path.exists():
        return None
    return read_json(path)


def normalize_file_label(value: str) -> str:
    match = re.match(r"^qmd://[^/]+/(.+)$", value)
    return match.group(1) if match else value


def normalize_expansion_step(step: str) -> str:
    lower = step.lower().strip()
    prefix, sep, body = lower.partition(":")
    if not sep:
        return lower

    tokens = set(re.findall(r"[a-z0-9]+", body))
    markers: list[str] = []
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
    if "how" in tokens:
        markers.append("how")
    if "used" in tokens or "use" in tokens:
        markers.append("used")

    if not markers:
        markers.append("other")

    return f"{prefix}:{'+'.join(markers)}"


def normalize_expansion_signature(prelude: list[str]) -> list[str]:
    return [normalize_expansion_step(step) for step in prelude]


def parse_qmd_expansion_prelude(output: str | None) -> list[str]:
    if not output:
        return []
    prelude: list[str] = []
    for line in output.splitlines():
        trimmed = line.lstrip()
        step = None
        for prefix in ("├─ ", "└─ "):
            if trimmed.startswith(prefix):
                step = trimmed[len(prefix):]
                break
        if step is not None:
            prelude.append(step)
    return prelude


def typed_plan_row_from_prelude(prelude: list[str]) -> dict[str, Any] | None:
    query_plan: list[str] = []
    for step in prelude:
        lower = step.strip().lower()
        if lower.startswith("expand:"):
            continue
        if lower.startswith(("lex:", "vec:", "intent:", "hyde:")):
            query_plan.append(step)
    if not query_plan:
        return None
    return {
        "hash": None,
        "hash_prefix": None,
        "query_plan": query_plan,
        "query_signature": normalize_expansion_signature(query_plan),
        "result_digest": digest_value(query_plan),
    }


def revealed_typed_query_steps_from_prelude(prelude: list[str]) -> list[str]:
    steps: list[str] = []
    seen: set[str] = set()
    for step in prelude:
        lower = step.strip().lower()
        if lower.startswith("expand:") or lower.startswith("hyde:"):
            continue
        if not lower.startswith(("intent:", "lex:", "vec:")):
            continue
        if step in seen:
            continue
        seen.add(step)
        steps.append(step)
    return steps


def revealed_hyde_text_from_prelude(prelude: list[str]) -> str | None:
    for step in prelude:
        prefix, _, body = step.partition(":")
        if prefix.strip().lower() != "hyde":
            continue
        text = body.strip()
        if text:
            return text
    return None


def read_revealed_typed_query_steps_from_capture_dir(capture_dir: pathlib.Path) -> list[str]:
    prelude = parse_qmd_expansion_prelude(read_text_if_exists(capture_dir / "stderr.txt"))
    if not prelude:
        prelude = parse_qmd_expansion_prelude(read_text_if_exists(capture_dir / "stdout.txt"))
    return revealed_typed_query_steps_from_prelude(prelude)


def read_revealed_hyde_text_from_capture_dir(capture_dir: pathlib.Path) -> str | None:
    prelude = parse_qmd_expansion_prelude(read_text_if_exists(capture_dir / "stderr.txt"))
    if not prelude:
        prelude = parse_qmd_expansion_prelude(read_text_if_exists(capture_dir / "stdout.txt"))
    return revealed_hyde_text_from_prelude(prelude)


def replay_query_source_from_record(record: dict[str, Any] | None) -> str | None:
    if not isinstance(record, dict):
        return None
    for key in ("query_document_source", "replay_query_source"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def preview_text(text: str | None, limit: int = 160) -> str | None:
    if text is None:
        return None
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3] + "..."


def first_divergence(left: list[str], right: list[str]) -> str:
    for index, (left_item, right_item) in enumerate(zip(left, right), start=1):
        if left_item != right_item:
            return f"#{index}: {left_item} != {right_item}"
    if len(left) != len(right):
        return f"length: left={len(left)} right={len(right)}"
    return "none"


def shared_prefix_length(left: list[str], right: list[str]) -> int:
    prefix = 0
    for left_item, right_item in zip(left, right):
        if left_item != right_item:
            break
        prefix += 1
    return prefix


def digest_result_text(value: Any) -> str | None:
    if isinstance(value, str):
        return sha256_text(value)
    return None


NOISY_DB_ROW_KEYS = {
    "rowid",
    "created_at",
    "updated_at",
    "modified_at",
    "embedded_at",
    "last_accessed_at",
}

BASE_LLM_CACHE_ROW_COLUMNS = {
    "rowid",
    "hash",
    "result",
    "created_at",
}

VECTOR_INDEX_TABLE_NAMES = (
    "vectors_vec_info",
    "vectors_vec_chunks",
    "vectors_vec_rowids",
    "vectors_vec_vector_chunks00",
)


class Snapshot:
    def __init__(self, *, source: str, label: str, phase: str, summary_path: pathlib.Path, summary: dict[str, Any], raw_config_text: str | None, parsed_config: Any, normalized_parsed_config: Any, store_config_rows: list[dict[str, Any]], store_collections_rows: list[dict[str, Any]], llm_cache_rows: list[dict[str, Any]], table_rows: dict[str, list[dict[str, Any]]], vector_index_semantics: Any, collection_name: str | None, workspace_root: str | None, qmd_home: str | None, config_path: str | None = None, sqlite_path: str | None = None):
        self.source = source
        self.label = label
        self.phase = phase
        self.summary_path = summary_path
        self.summary = summary
        self.raw_config_text = raw_config_text
        self.parsed_config = parsed_config
        self.normalized_parsed_config = normalized_parsed_config
        self.store_config_rows = store_config_rows
        self.store_collections_rows = store_collections_rows
        self.llm_cache_rows = llm_cache_rows
        self.table_rows = table_rows
        self.vector_index_semantics = vector_index_semantics
        self.collection_name = collection_name
        self.workspace_root = workspace_root
        self.qmd_home = qmd_home
        self.config_path = config_path
        self.sqlite_path = sqlite_path

    def replacement_pairs(self) -> list[tuple[str, str]]:
        pairs: list[tuple[str, str]] = []
        if self.collection_name:
            pairs.append((f"qmd://{self.collection_name}/", "qmd://<collection>/"))
        for token in ("<workspace-root>", "<workdir>"):
            pairs.append((token, "<root>"))
        for token in ("<qmd-home>",):
            pairs.append((token, "<qmd-home>"))
        if self.qmd_home:
            pairs.append((self.qmd_home, "<qmd-home>"))
        if self.workspace_root:
            pairs.append((self.workspace_root, "<root>"))
            pairs.append((f"{self.workspace_root}/fixtures/corpus", "<corpus-root>"))
        if self.collection_name:
            pairs.append((self.collection_name, "<collection>"))
        for token in ("<root>/fixtures/corpus", "<workdir>/fixtures/corpus", "<workspace-root>/fixtures/corpus"):
            pairs.append((token, "<corpus-root>"))
        return [pair for pair in pairs if pair[0]]

    def canonicalize_text(self, text: str) -> str:
        canonical = text
        for source, target in self.replacement_pairs():
            canonical = canonical.replace(source, target)
        return canonical

    def canonicalize_value(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.canonicalize_text(value)
        if isinstance(value, list):
            return [self.canonicalize_value(item) for item in value]
        if isinstance(value, dict):
            return {self.canonicalize_text(str(key)): self.canonicalize_value(item) for key, item in value.items()}
        return value

    def canonicalize_db_value(self, value: Any) -> Any:
        if isinstance(value, str):
            return self.canonicalize_text(value)
        if isinstance(value, list):
            return [self.canonicalize_db_value(item) for item in value]
        if isinstance(value, dict):
            blob = self.normalize_blob_summary(value)
            if blob is not None:
                return blob
            return {
                self.canonicalize_text(str(key)): self.canonicalize_db_value(item)
                for key, item in value.items()
            }
        return value

    def normalize_blob_summary(self, value: dict[str, Any]) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            return None

        if not any(key in value for key in ("size_bytes", "bytes_sha256", "sha256", "blob_len")):
            return None

        size = value.get("size_bytes")
        if size is None:
            size = value.get("size")
        if size is None:
            size = value.get("blob_len")

        digest = value.get("bytes_sha256")
        if digest is None:
            digest = value.get("sha256")

        if size is None and digest is None:
            return None

        normalized: dict[str, Any] = {}
        if size is not None:
            normalized["size_bytes"] = size
        if digest is not None:
            normalized["bytes_sha256"] = digest

        for key, item in value.items():
            if key in {"size_bytes", "size", "blob_len", "bytes_sha256", "sha256"}:
                continue
            normalized[self.canonicalize_text(str(key))] = self.canonicalize_db_value(item)

        return normalized

    def strip_blob_digests(self, value: Any) -> Any:
        if isinstance(value, list):
            return [self.strip_blob_digests(item) for item in value]
        if isinstance(value, dict):
            if "size_bytes" in value or "bytes_sha256" in value:
                normalized: dict[str, Any] = {}
                if "size_bytes" in value:
                    normalized["size_bytes"] = value["size_bytes"]
                for key, item in value.items():
                    if key in {"bytes_sha256", "size_bytes"}:
                        continue
                    normalized[key] = self.strip_blob_digests(item)
                return normalized
            return {key: self.strip_blob_digests(item) for key, item in value.items()}
        return value

    def canonical_parsed_config(self) -> Any:
        if self.parsed_config is None:
            return None
        return self.canonicalize_value(self.parsed_config)

    def sanitize_db_rows(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        sanitized: list[dict[str, Any]] = []
        for row in rows:
            sanitized.append({key: value for key, value in row.items() if key not in NOISY_DB_ROW_KEYS})
        return sanitized

    def canonical_store_config_rows(self) -> list[dict[str, Any]]:
        canonical_rows = self.canonicalize_value(self.sanitize_db_rows(self.store_config_rows))
        canonical_parsed_config = self.canonical_parsed_config()
        canonical_parsed_config_digest = (
            digest_value(canonical_parsed_config)
            if canonical_parsed_config is not None
            else None
        )

        normalized_rows: list[dict[str, Any]] = []
        for row in canonical_rows:
            if not isinstance(row, dict):
                normalized_rows.append(row)
                continue

            normalized_row = dict(row)
            if (
                canonical_parsed_config_digest is not None
                and normalized_row.get("key") == "config_hash"
            ):
                normalized_row["value"] = canonical_parsed_config_digest
            normalized_rows.append(normalized_row)

        return normalized_rows

    def canonical_store_collections_rows(self) -> list[dict[str, Any]]:
        return self.canonicalize_value(self.sanitize_db_rows(self.store_collections_rows))

    def sqlite_summary(self) -> dict[str, Any]:
        sqlite_summary = self.summary.get("sqlite")
        if not isinstance(sqlite_summary, dict):
            return {}
        nested_summary = sqlite_summary.get("summary")
        if isinstance(nested_summary, dict):
            return nested_summary
        return sqlite_summary

    def sqlite_summary_value(self, key: str) -> Any:
        return self.sqlite_summary().get(key)

    def raw_table_rows(self, table_name: str) -> list[dict[str, Any]]:
        rows = self.table_rows.get(table_name) or []
        dict_rows = [row for row in rows if isinstance(row, dict)]
        return self.sanitize_db_rows(dict_rows)

    def canonical_table_rows(self, table_name: str) -> list[dict[str, Any]]:
        return self.canonicalize_db_value(self.raw_table_rows(table_name))

    def raw_vector_index_tables(self) -> dict[str, list[dict[str, Any]]]:
        return {
            table_name: self.raw_table_rows(table_name)
            for table_name in VECTOR_INDEX_TABLE_NAMES
            if self.table_rows.get(table_name)
        }

    def canonical_vector_index_tables(self) -> dict[str, list[dict[str, Any]]]:
        return {
            table_name: self.canonical_table_rows(table_name)
            for table_name in VECTOR_INDEX_TABLE_NAMES
            if self.table_rows.get(table_name)
        }

    def canonical_vector_index_shape_tables(self) -> dict[str, list[dict[str, Any]]]:
        return self.strip_blob_digests(self.canonical_vector_index_tables())

    def canonical_vector_index_semantics(self) -> Any:
        if not isinstance(self.vector_index_semantics, dict):
            return None
        if not self.vector_index_semantics.get("exists"):
            return None
        return self.canonicalize_db_value(self.vector_index_semantics)

    def qmd_home_manifest(self) -> list[dict[str, Any]]:
        manifest = self.summary.get("qmd_home_manifest")
        if isinstance(manifest, list):
            return [entry for entry in manifest if isinstance(entry, dict)]
        manifest = self.summary.get("manifest")
        if isinstance(manifest, list):
            return [entry for entry in manifest if isinstance(entry, dict)]
        return []

    def canonical_qmd_home_manifest(self) -> list[dict[str, Any]]:
        return self.canonical_qmd_home_manifest_structure()

    def canonical_qmd_home_manifest_structure(self) -> list[dict[str, Any]]:
        canonical_entries: list[dict[str, Any]] = []
        for entry in self.qmd_home_manifest():
            path = entry.get("path_normalized") or entry.get("path")
            target = entry.get("target_normalized") or entry.get("target")
            kind = entry.get("kind") or entry.get("type")
            normalized: dict[str, Any] = {}
            if kind is not None:
                normalized["kind"] = self.canonicalize_text(str(kind))
            if path is not None:
                canonical_path = self.canonicalize_text(str(path))
                if canonical_path.startswith("<qmd-home>/"):
                    canonical_path = canonical_path[len("<qmd-home>/"):]
                normalized["path"] = canonical_path
            if target is not None:
                normalized["target"] = self.canonicalize_text(str(target))
            canonical_entries.append(normalized)
        return sorted(
            canonical_entries,
            key=lambda item: (
                str(item.get("path") or ""),
                str(item.get("kind") or ""),
                str(item.get("target") or ""),
            ),
        )

    def canonical_qmd_home_manifest_content(self) -> list[dict[str, Any]]:
        canonical_entries: list[dict[str, Any]] = []
        for entry in self.qmd_home_manifest():
            path = entry.get("path_normalized") or entry.get("path")
            target = entry.get("target_normalized") or entry.get("target")
            kind = entry.get("kind") or entry.get("type")
            content_digest = (
                entry.get("normalized_sha256")
                or entry.get("sha256")
                or entry.get("raw_sha256")
            )
            size = entry.get("size_bytes") if entry.get("size_bytes") is not None else entry.get("size")
            normalized: dict[str, Any] = {}
            if kind is not None:
                normalized_kind = self.canonicalize_text(str(kind))
                normalized["kind"] = normalized_kind
            else:
                normalized_kind = None
            if path is not None:
                canonical_path = self.canonicalize_text(str(path))
                if canonical_path.startswith("<qmd-home>/"):
                    canonical_path = canonical_path[len("<qmd-home>/"):]
                normalized["path"] = canonical_path
            if normalized_kind == "symlink" and target is not None:
                normalized["target"] = self.canonicalize_text(str(target))
            if normalized_kind == "file":
                if content_digest is not None:
                    normalized["content_digest"] = self.canonicalize_text(str(content_digest))
                if size is not None:
                    normalized["size_bytes"] = size
            canonical_entries.append(normalized)
        return sorted(
            canonical_entries,
            key=lambda item: (
                str(item.get("path") or ""),
                str(item.get("kind") or ""),
                str(item.get("target") or ""),
                str(item.get("content_digest") or ""),
                str(item.get("size_bytes") or ""),
            ),
        )

    def workspace_manifest(self) -> list[dict[str, Any]]:
        manifest = self.summary.get("workspace_manifest")
        if isinstance(manifest, list):
            return [entry for entry in manifest if isinstance(entry, dict)]
        return []

    def canonical_workspace_manifest_structure(self) -> list[dict[str, Any]]:
        canonical_entries: list[dict[str, Any]] = []
        for entry in self.workspace_manifest():
            path = entry.get("path_normalized") or entry.get("path")
            target = entry.get("target_normalized") or entry.get("target")
            kind = entry.get("kind") or entry.get("type")
            normalized: dict[str, Any] = {}
            if kind is not None:
                normalized["kind"] = self.canonicalize_text(str(kind))
            if path is not None:
                canonical_path = self.canonicalize_text(str(path))
                if canonical_path.startswith("<root>/"):
                    canonical_path = canonical_path[len("<root>/"):]
                normalized["path"] = canonical_path
            if target is not None:
                normalized["target"] = self.canonicalize_text(str(target))
            canonical_entries.append(normalized)
        return sorted(
            canonical_entries,
            key=lambda item: (
                str(item.get("path") or ""),
                str(item.get("kind") or ""),
                str(item.get("target") or ""),
            ),
        )

    def canonical_workspace_manifest_content(self) -> list[dict[str, Any]]:
        canonical_entries: list[dict[str, Any]] = []
        for entry in self.workspace_manifest():
            path = entry.get("path_normalized") or entry.get("path")
            target = entry.get("target_normalized") or entry.get("target")
            kind = entry.get("kind") or entry.get("type")
            content_digest = (
                entry.get("normalized_sha256")
                or entry.get("sha256")
                or entry.get("raw_sha256")
            )
            size = entry.get("size_bytes") if entry.get("size_bytes") is not None else entry.get("size")
            normalized: dict[str, Any] = {}
            if kind is not None:
                normalized_kind = self.canonicalize_text(str(kind))
                normalized["kind"] = normalized_kind
            else:
                normalized_kind = None
            if path is not None:
                canonical_path = self.canonicalize_text(str(path))
                if canonical_path.startswith("<root>/"):
                    canonical_path = canonical_path[len("<root>/"):]
                normalized["path"] = canonical_path
            if normalized_kind == "symlink" and target is not None:
                normalized["target"] = self.canonicalize_text(str(target))
            if normalized_kind == "file":
                if content_digest is not None:
                    normalized["content_digest"] = self.canonicalize_text(str(content_digest))
                if size is not None:
                    normalized["size_bytes"] = size
            canonical_entries.append(normalized)
        return sorted(
            canonical_entries,
            key=lambda item: (
                str(item.get("path") or ""),
                str(item.get("kind") or ""),
                str(item.get("target") or ""),
                str(item.get("content_digest") or ""),
                str(item.get("size_bytes") or ""),
            ),
        )

    def canonical_models_summary(self) -> dict[str, Any]:
        models = self.summary.get("models")
        if not isinstance(models, dict):
            return {}

        normalized: dict[str, Any] = {}
        kind = models.get("kind") or models.get("mode")
        if kind is not None:
            normalized["kind"] = self.canonicalize_text(str(kind))
        target = models.get("target_normalized") or models.get("target")
        if target is not None:
            normalized["target"] = self.canonicalize_text(str(target))
        entries = models.get("entries")
        if isinstance(entries, list):
            normalized_entries: list[Any] = []
            for entry in entries:
                if isinstance(entry, str):
                    normalized_entries.append(self.canonicalize_text(entry))
                elif isinstance(entry, dict):
                    normalized_entry: dict[str, Any] = {}
                    for field in ("path", "name", "kind", "type", "target", "sha256", "normalized_sha256", "size"):
                        value = entry.get(field)
                        if value is None:
                            continue
                        key = "kind" if field == "type" else field
                        normalized_entry[key] = self.canonicalize_text(str(value)) if isinstance(value, str) else value
                    if normalized_entry:
                        normalized_entries.append(normalized_entry)
            normalized["entries"] = normalized_entries
        return normalized

    def canonical_workspace_summary(self) -> dict[str, Any]:
        workspace = self.summary.get("workspace")
        if not isinstance(workspace, dict):
            workspace = {
                "workspace_root": self.workspace_root,
                "collection_name": self.collection_name,
                "collection_uri_prefix": f"qmd://{self.collection_name}" if self.collection_name else None,
                "qmd_env": {
                    "home": self.qmd_home,
                },
            }

        normalized: dict[str, Any] = {}
        workspace_root = workspace.get("workspace_root") or workspace.get("workspace_root_normalized")
        if workspace_root is not None:
            normalized["workspace_root"] = self.canonicalize_text(str(workspace_root))
        collection_name = workspace.get("collection_name")
        if collection_name is not None:
            normalized["collection_name"] = self.canonicalize_text(str(collection_name))
        collection_uri_prefix = workspace.get("collection_uri_prefix")
        if collection_uri_prefix is not None:
            normalized["collection_uri_prefix"] = self.canonicalize_text(str(collection_uri_prefix))

        qmd_env = workspace.get("qmd_env")
        if isinstance(qmd_env, dict):
            normalized_qmd_env: dict[str, Any] = {}
            for field in (
                "home",
                "home_normalized",
                "pwd",
                "xdg_config_home",
                "xdg_cache_home",
                "xdg_data_home",
                "xdg_state_home",
                "shared_models_source",
            ):
                value = qmd_env.get(field)
                if value is None:
                    continue
                key = "home" if field == "home_normalized" else field
                if key in normalized_qmd_env:
                    continue
                normalized_qmd_env[key] = self.canonicalize_text(str(value))
            if normalized_qmd_env:
                normalized["qmd_env"] = normalized_qmd_env

        return normalized

    def canonical_paths_summary(self) -> dict[str, Any]:
        paths = self.summary.get("paths")
        if not isinstance(paths, dict):
            paths = {}

        normalized: dict[str, Any] = {}
        config_path = (
            paths.get("config_path")
            or paths.get("config_path_normalized")
            or self.config_path
            or self.summary.get("config_path")
        )
        sqlite_path = (
            paths.get("sqlite_path")
            or paths.get("sqlite_path_normalized")
            or self.sqlite_path
            or self.summary.get("sqlite_path")
        )
        if config_path is not None:
            normalized["config_path"] = self.canonicalize_text(str(config_path))
        if sqlite_path is not None:
            normalized["sqlite_path"] = self.canonicalize_text(str(sqlite_path))
        return normalized

    def store_config_hash_match(self) -> Any:
        return self.summary.get("store_config_hash_match") or (self.summary.get("sqlite") or {}).get("store_config_hash_match")

    def typed_plan_rows(self) -> list[dict[str, Any]]:
        typed_rows: list[dict[str, Any]] = []
        llm_cache_row_columns = snapshot_llm_cache_row_columns(self)
        llm_cache_extra_columns = llm_cache_extra_capture_columns(llm_cache_row_columns)
        for row in self.llm_cache_rows:
            result = row.get("result")
            query_plan: list[str] | None = None
            query_signature: list[str] | None = None
            if isinstance(result, str):
                try:
                    parsed = json.loads(result)
                except json.JSONDecodeError:
                    parsed = None
                if isinstance(parsed, list):
                    candidate: list[str] = []
                    for item in parsed:
                        if not isinstance(item, dict):
                            candidate = []
                            break
                        step_type = item.get("type")
                        query = item.get("query")
                        if not isinstance(step_type, str) or not isinstance(query, str):
                            candidate = []
                            break
                        candidate.append(f"{step_type}: {query}")
                    if candidate:
                        query_plan = candidate
                        query_signature = normalize_expansion_signature(candidate)
            if query_plan is None:
                result_summary = row.get("result_summary")
                if isinstance(result_summary, dict) and result_summary.get("kind") == "typed-query-plan":
                    query_plan = [str(item) for item in result_summary.get("query_plan") or []]
                    query_signature = [str(item) for item in result_summary.get("query_signature") or normalize_expansion_signature(query_plan)]
            if query_plan is None:
                continue
            typed_row = {
                "rowid": llm_cache_rowid(row),
                "hash": row.get("hash"),
                "hash_prefix": (row.get("hash") or "")[:12] or None,
                "query_plan": [self.canonicalize_text(step) for step in query_plan],
                "query_signature": query_signature or normalize_expansion_signature(query_plan),
                "result_digest": row.get("result_digest") or digest_result_text(result),
            }

            if typed_row["rowid"] is None:
                typed_row.pop("rowid")

            if llm_cache_row_columns:
                typed_row["llm_cache_row_columns"] = llm_cache_row_columns
                typed_row["llm_cache_extra_columns"] = llm_cache_extra_columns

            preserved_input_digest = row.get("preserved_input_digest")
            if isinstance(preserved_input_digest, str) and preserved_input_digest:
                typed_row["preserved_input_digest"] = preserved_input_digest

            preserved_input_columns = [
                str(item)
                for item in (row.get("preserved_input_columns") or [])
                if item is not None
            ]
            if preserved_input_columns:
                typed_row["preserved_input_columns"] = preserved_input_columns

            preserved_input_summary = row.get("preserved_input_summary")
            if isinstance(preserved_input_summary, dict) and preserved_input_summary:
                typed_row["preserved_input_summary"] = preserved_input_summary

            typed_rows.append(typed_row)
        return typed_rows


def load_maintained_snapshot(summary_path: pathlib.Path, *, label: str, phase: str) -> Snapshot:
    summary = read_json(summary_path)
    raw_config_text = read_text_if_exists(summary_path.parent / "index.raw.yml") or summary.get("raw_config_text")
    parsed_config = read_json_if_exists(summary_path.parent / "index.parsed.json")
    if parsed_config is None:
        parsed_config = summary.get("parsed_config")
    normalized_parsed_config = read_json_if_exists(summary_path.parent / "index.parsed.normalized.json")
    if normalized_parsed_config is None:
        normalized_parsed_config = summary.get("normalized_parsed_config")
    sqlite = summary.get("sqlite") or {}
    store_tables = sqlite.get("store_tables") or {}
    store_config_rows = ((store_tables.get("store_config") or {}).get("rows") or [])
    store_collections_rows = ((store_tables.get("store_collections") or {}).get("rows") or [])
    llm_cache_rows = sqlite.get("llm_cache_rows") or []
    raw_table_rows = sqlite.get("table_rows") or sqlite.get("table_summaries") or {}
    table_rows = {}
    for table_name in (
        "content",
        "content_vectors",
        "documents",
        *VECTOR_INDEX_TABLE_NAMES,
    ):
        entry = raw_table_rows.get(table_name)
        if isinstance(entry, dict):
            table_rows[table_name] = entry.get("rows") or []
        elif isinstance(entry, list):
            table_rows[table_name] = entry
    return Snapshot(
        source="maintained",
        label=label,
        phase=phase,
        summary_path=summary_path,
        summary=summary,
        raw_config_text=raw_config_text,
        parsed_config=parsed_config,
        normalized_parsed_config=normalized_parsed_config,
        store_config_rows=store_config_rows,
        store_collections_rows=store_collections_rows,
        llm_cache_rows=llm_cache_rows,
        table_rows=table_rows,
        vector_index_semantics=sqlite.get("vector_index_semantics"),
        collection_name=summary.get("collection_name"),
        workspace_root=summary.get("workdir"),
        qmd_home=summary.get("qmd_home"),
        config_path=summary.get("config_path"),
        sqlite_path=summary.get("sqlite_path"),
    )


def load_split_snapshot(summary_path: pathlib.Path, *, label: str, phase: str) -> Snapshot:
    summary = read_json(summary_path)
    raw_config_text = read_text_if_exists(summary_path.parent / "index.raw.yml")
    parsed_config = read_json_if_exists(summary_path.parent / "index.parsed.json")
    normalized_parsed_config = read_json_if_exists(summary_path.parent / "index.parsed.normalized.json")
    sqlite = summary.get("sqlite") or {}
    sqlite_summary = sqlite.get("summary") or {}
    workspace = summary.get("workspace") or {}
    qmd_env = workspace.get("qmd_env") or {}
    raw_table_rows = sqlite_summary.get("table_rows") or {}
    table_rows = {}
    for table_name in (
        "content",
        "content_vectors",
        "documents",
        *VECTOR_INDEX_TABLE_NAMES,
    ):
        entry = raw_table_rows.get(table_name, sqlite_summary.get(table_name))
        if isinstance(entry, dict):
            table_rows[table_name] = entry.get("rows") or []
        elif isinstance(entry, list):
            table_rows[table_name] = entry
    return Snapshot(
        source="split",
        label=label,
        phase=phase,
        summary_path=summary_path,
        summary=summary,
        raw_config_text=raw_config_text,
        parsed_config=parsed_config,
        normalized_parsed_config=normalized_parsed_config,
        store_config_rows=sqlite_summary.get("store_config") or [],
        store_collections_rows=sqlite_summary.get("store_collections") or [],
        llm_cache_rows=sqlite_summary.get("llm_cache_rows") or sqlite_summary.get("llm_cache") or [],
        table_rows=table_rows,
        vector_index_semantics=sqlite_summary.get("vector_index_semantics"),
        collection_name=workspace.get("collection_name"),
        workspace_root=workspace.get("workspace_root"),
        qmd_home=qmd_env.get("home"),
        config_path=((summary.get("paths") or {}).get("config_path")),
        sqlite_path=((summary.get("paths") or {}).get("sqlite_path")),
    )


class MaintainedRun:
    def __init__(self, record: dict[str, Any], pre_snapshot: Snapshot, post_snapshot: Snapshot, reset_record: dict[str, Any] | None = None, reset_pre_snapshot: Snapshot | None = None, reset_post_snapshot: Snapshot | None = None, revealed_typed_query_steps: list[str] | None = None, reset_revealed_typed_query_steps: list[str] | None = None, revealed_hyde_text: str | None = None, reset_revealed_hyde_text: str | None = None, query_document_source: str | None = None, replay_record: dict[str, Any] | None = None):
        self.record = record
        self.run_label = str(record["run_label"])
        self.pre_snapshot = pre_snapshot
        self.post_snapshot = post_snapshot
        self.reset_record = reset_record
        self.reset_pre_snapshot = reset_pre_snapshot
        self.reset_post_snapshot = reset_post_snapshot
        self.revealed_typed_query_steps = revealed_typed_query_steps or []
        self.reset_revealed_typed_query_steps = reset_revealed_typed_query_steps or []
        self.revealed_hyde_text = revealed_hyde_text
        self.reset_revealed_hyde_text = reset_revealed_hyde_text
        self.query_document_source = query_document_source
        self.replay_record = replay_record


class SplitBundle:
    def __init__(self, summary_path: pathlib.Path, summary: dict[str, Any], pre_snapshot: Snapshot, post_snapshot: Snapshot, qmd_command: dict[str, Any] | None = None, reset_qmd_command: dict[str, Any] | None = None, reset_pre_snapshot: Snapshot | None = None, reset_post_snapshot: Snapshot | None = None):
        self.summary_path = summary_path
        self.summary = summary
        self.pre_snapshot = pre_snapshot
        self.post_snapshot = post_snapshot
        self.qmd_command = qmd_command
        self.reset_qmd_command = reset_qmd_command
        self.reset_pre_snapshot = reset_pre_snapshot
        self.reset_post_snapshot = reset_post_snapshot


def load_maintained_runs(report_dir: pathlib.Path) -> list[MaintainedRun]:
    records_by_label: dict[str, dict[str, Any]] = {}
    reset_records_by_label: dict[str, dict[str, Any]] = {}
    replay_records_by_label: dict[str, dict[str, Any]] = {}
    for line in (report_dir / "probe-results.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record.get("tool") == "qmd-default":
            records_by_label[str(record["run_label"])] = record
        elif record.get("tool") == "qmd-llm-cache-reset-rerun" and record.get("mode") == "default":
            reset_records_by_label[str(record["run_label"])] = record
        elif record.get("tool") == "qmd-revealed-replay" and record.get("mode") == "default":
            replay_records_by_label[str(record["run_label"])] = record

    runs: list[MaintainedRun] = []
    for run_label, record in sorted(records_by_label.items()):
        pre_summary = report_dir / "qmd-state" / "after-embed-before-query" / run_label / "summary.json"
        post_summary = report_dir / "qmd-state" / "after-default-query" / run_label / "summary.json"
        reset_pre_summary = report_dir / "qmd-state" / "after-llm-cache-reset-before-query" / run_label / "summary.json"
        reset_post_summary = report_dir / "qmd-state" / "after-llm-cache-reset-default-query" / run_label / "summary.json"
        runs.append(
            MaintainedRun(
                record=record,
                pre_snapshot=load_maintained_snapshot(pre_summary, label=run_label, phase="after-embed-before-query"),
                post_snapshot=load_maintained_snapshot(post_summary, label=run_label, phase="after-default-query"),
                reset_record=reset_records_by_label.get(run_label),
                reset_pre_snapshot=load_maintained_snapshot(reset_pre_summary, label=run_label, phase="after-llm-cache-reset-before-query") if reset_pre_summary.exists() else None,
                reset_post_snapshot=load_maintained_snapshot(reset_post_summary, label=run_label, phase="after-llm-cache-reset-default-query") if reset_post_summary.exists() else None,
                revealed_typed_query_steps=read_revealed_typed_query_steps_from_capture_dir(report_dir / "qmd-default" / "default" / run_label),
                reset_revealed_typed_query_steps=read_revealed_typed_query_steps_from_capture_dir(report_dir / "qmd-llm-cache-reset-rerun" / "default" / run_label),
                revealed_hyde_text=read_revealed_hyde_text_from_capture_dir(report_dir / "qmd-default" / "default" / run_label),
                reset_revealed_hyde_text=read_revealed_hyde_text_from_capture_dir(report_dir / "qmd-llm-cache-reset-rerun" / "default" / run_label),
                query_document_source=replay_query_source_from_record(replay_records_by_label.get(run_label)),
                replay_record=replay_records_by_label.get(run_label),
            )
        )
    return runs


REQUIRED_MULTI_SPLIT_BUNDLE_LAYOUT_PATHS = (
    "summary.json",
    "qmd-state-after-embed-before-query/summary.json",
    "qmd-state-after-default-query/summary.json",
)

REQUIRED_MULTI_SPLIT_BUNDLE_COMMAND_CAPTURE_PATHS = (
    "qmd/summary.json",
    "qmd-after-llm-cache-reset/summary.json",
)


def discover_split_bundle_input_dirs(input_paths: list[pathlib.Path]) -> list[dict[str, Any]]:
    discovered: list[dict[str, Any]] = []
    seen: set[str] = set()

    for input_path in input_paths:
        resolved_input_path = input_path.resolve(strict=False)
        candidate_paths: list[pathlib.Path]
        source_kind: str
        discovered_from: str | None = None

        if (input_path / "summary.json").exists():
            candidate_paths = [input_path]
            source_kind = "direct-bundle"
        elif input_path.is_dir():
            candidate_paths = sorted(child for child in input_path.iterdir() if child.is_dir())
            source_kind = "expanded-root"
            discovered_from = str(resolved_input_path)
            if not candidate_paths:
                candidate_paths = [input_path]
                source_kind = "direct-path"
                discovered_from = None
        else:
            candidate_paths = [input_path]
            source_kind = "direct-path"

        for candidate_path in candidate_paths:
            resolved_candidate_path = str(candidate_path.resolve(strict=False))
            if resolved_candidate_path in seen:
                continue
            seen.add(resolved_candidate_path)
            entry = {
                "bundle_dir": resolved_candidate_path,
                "bundle_label": candidate_path.name or str(candidate_path),
                "input_path": str(resolved_input_path),
                "source_kind": source_kind,
            }
            if discovered_from is not None:
                entry["discovered_from"] = discovered_from
            discovered.append(entry)

    return discovered


def summarize_multi_split_bundle_input_compatibility(bundle_dirs: list[pathlib.Path]) -> dict[str, Any]:
    bundle_summaries: list[dict[str, Any]] = []
    compatible_bundle_dirs: list[str] = []
    incompatible_bundle_summaries: list[dict[str, Any]] = []
    command_capture_compatible_bundle_dirs: list[str] = []
    command_capture_incompatible_bundle_summaries: list[dict[str, Any]] = []

    discovered_bundle_inputs = discover_split_bundle_input_dirs(bundle_dirs)

    for discovered_bundle in discovered_bundle_inputs:
        bundle_dir = pathlib.Path(str(discovered_bundle["bundle_dir"]))
        missing_paths = [
            relative_path
            for relative_path in REQUIRED_MULTI_SPLIT_BUNDLE_LAYOUT_PATHS
            if not (bundle_dir / relative_path).exists()
        ]
        missing_command_capture_paths = [
            relative_path
            for relative_path in REQUIRED_MULTI_SPLIT_BUNDLE_COMMAND_CAPTURE_PATHS
            if not (bundle_dir / relative_path).exists()
        ]
        compatible = not missing_paths
        command_capture_compatible = compatible and not missing_command_capture_paths
        bundle_summary = dict(discovered_bundle)
        bundle_summary["compatible"] = compatible
        bundle_summary["command_capture_compatible"] = command_capture_compatible
        if missing_paths:
            bundle_summary["missing_paths"] = missing_paths
            incompatible_bundle_summaries.append(bundle_summary)
        else:
            compatible_bundle_dirs.append(str(bundle_dir.resolve(strict=False)))
            if command_capture_compatible:
                command_capture_compatible_bundle_dirs.append(str(bundle_dir.resolve(strict=False)))
            else:
                bundle_summary["missing_command_capture_paths"] = missing_command_capture_paths
                command_capture_incompatible_bundle_summaries.append(bundle_summary)
        bundle_summaries.append(bundle_summary)

    return {
        "required_layout_paths": list(REQUIRED_MULTI_SPLIT_BUNDLE_LAYOUT_PATHS),
        "required_command_capture_paths": list(REQUIRED_MULTI_SPLIT_BUNDLE_COMMAND_CAPTURE_PATHS),
        "input_path_count": len(bundle_dirs),
        "provided_bundle_count": len(bundle_summaries),
        "compatible_bundle_count": len(compatible_bundle_dirs),
        "incompatible_bundle_count": len(incompatible_bundle_summaries),
        "compatible_bundle_dirs": compatible_bundle_dirs,
        "command_capture_compatible_bundle_count": len(command_capture_compatible_bundle_dirs),
        "command_capture_incompatible_bundle_count": len(command_capture_incompatible_bundle_summaries),
        "command_capture_compatible_bundle_dirs": command_capture_compatible_bundle_dirs,
        "bundle_summaries": bundle_summaries,
        "incompatible_bundle_summaries": incompatible_bundle_summaries,
        "command_capture_incompatible_bundle_summaries": command_capture_incompatible_bundle_summaries,
    }


def render_incompatible_split_bundle_layout_summaries(incompatible_bundle_summaries: list[dict[str, Any]]) -> str:
    rendered_entries: list[str] = []
    for entry in incompatible_bundle_summaries:
        bundle_label = str(entry.get("bundle_label") or "<none>")
        missing_paths = ", ".join(entry.get("missing_paths") or ["<none>"])
        discovered_from = entry.get("discovered_from")
        if discovered_from:
            rendered_entries.append(f"{bundle_label} (from {discovered_from}) missing {missing_paths}")
        else:
            rendered_entries.append(f"{bundle_label} missing {missing_paths}")
    return "; ".join(rendered_entries)


def render_incompatible_split_bundle_command_capture_summaries(incompatible_bundle_summaries: list[dict[str, Any]]) -> str:
    rendered_entries: list[str] = []
    for entry in incompatible_bundle_summaries:
        bundle_label = str(entry.get("bundle_label") or "<none>")
        missing_paths = ", ".join(entry.get("missing_command_capture_paths") or ["<none>"])
        discovered_from = entry.get("discovered_from")
        if discovered_from:
            rendered_entries.append(f"{bundle_label} (from {discovered_from}) missing {missing_paths}")
        else:
            rendered_entries.append(f"{bundle_label} missing {missing_paths}")
    return "; ".join(rendered_entries)


def load_split_bundle(bundle_dir: pathlib.Path) -> SplitBundle:
    summary = read_json(bundle_dir / "summary.json")
    reset_pre_summary = bundle_dir / "qmd-state-after-llm-cache-reset-before-query" / "summary.json"
    reset_post_summary = bundle_dir / "qmd-state-after-llm-cache-reset-query" / "summary.json"
    return SplitBundle(
        summary_path=bundle_dir / "summary.json",
        summary=summary,
        pre_snapshot=load_split_snapshot(bundle_dir / "qmd-state-after-embed-before-query" / "summary.json", label="split", phase="after-embed-before-query"),
        post_snapshot=load_split_snapshot(bundle_dir / "qmd-state-after-default-query" / "summary.json", label="split", phase="after-default-query"),
        qmd_command=read_json_if_exists(bundle_dir / "qmd" / "summary.json"),
        reset_qmd_command=read_json_if_exists(bundle_dir / "qmd-after-llm-cache-reset" / "summary.json"),
        reset_pre_snapshot=load_split_snapshot(reset_pre_summary, label="split", phase="after-llm-cache-reset-before-query") if reset_pre_summary.exists() else None,
        reset_post_snapshot=load_split_snapshot(reset_post_summary, label="split", phase="after-llm-cache-reset-query") if reset_post_summary.exists() else None,
    )


def relation(left: Any, right: Any) -> str:
    return "same" if left == right else "different"


def canonicalize_filesystem_path(path_text: str) -> str:
    path = pathlib.Path(path_text)
    try:
        if path.exists():
            return str(path.resolve())
    except OSError:
        pass
    return str(path)


def summarize_runtime_path_resolution(
    snapshot: Snapshot,
    path_value: str,
    command_binary: dict[str, Any] | None,
) -> dict[str, Any]:
    raw_path_entries = [entry for entry in path_value.split(os.pathsep) if entry]

    program = None
    resolved_path = None
    if isinstance(command_binary, dict):
        raw_program = command_binary.get("program")
        if isinstance(raw_program, str) and raw_program:
            program = pathlib.Path(raw_program).name
        for key in ("canonical_path", "resolved_path", "requested_path"):
            candidate = command_binary.get(key)
            if isinstance(candidate, str) and candidate:
                resolved_path = snapshot.canonicalize_text(canonicalize_filesystem_path(candidate))
                break

    resolved_command_dir = None
    if resolved_path is not None:
        resolved_command_dir = snapshot.canonicalize_text(str(pathlib.Path(resolved_path).parent))

    candidate_entries: list[dict[str, Any]] = []
    if program:
        for raw_index, raw_entry in enumerate(raw_path_entries):
            entry_path = pathlib.Path(raw_entry)
            candidate_path = entry_path / program
            if not candidate_path.exists() or not candidate_path.is_file():
                continue

            candidate_entries.append(
                {
                    "raw_index": raw_index,
                    "canonical_dir": snapshot.canonicalize_text(
                        canonicalize_filesystem_path(raw_entry)
                    ),
                    "canonical_path": snapshot.canonicalize_text(
                        canonicalize_filesystem_path(str(candidate_path))
                    ),
                }
            )

    resolved_candidate_rank = None
    if resolved_path is not None:
        for rank, entry in enumerate(candidate_entries):
            if entry.get("canonical_path") == resolved_path:
                resolved_candidate_rank = rank
                break

    shadow_candidate_dirs_before_resolved = []
    if resolved_candidate_rank is None:
        shadow_candidate_dirs_before_resolved = [
            str(entry.get("canonical_dir"))
            for entry in candidate_entries
            if entry.get("canonical_dir")
        ]
    else:
        shadow_candidate_dirs_before_resolved = [
            str(entry.get("canonical_dir"))
            for entry in candidate_entries[:resolved_candidate_rank]
            if entry.get("canonical_dir")
        ]

    return {
        "program": program,
        "resolved_path": resolved_path,
        "resolved_command_dir": resolved_command_dir,
        "candidate_count": len(candidate_entries),
        "resolved_candidate_present": resolved_candidate_rank is not None,
        "resolved_candidate_rank": resolved_candidate_rank,
        "first_candidate_matches_resolved_path": resolved_candidate_rank == 0,
        "shadow_candidate_count_before_resolved": len(shadow_candidate_dirs_before_resolved),
        "shadow_candidate_dirs_before_resolved": shadow_candidate_dirs_before_resolved,
    }


def canonical_command_context(snapshot: Snapshot, record: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(record, dict):
        return {}

    raw_argv = record.get("command_argv_effective")
    if raw_argv is None:
        raw_argv = record.get("command_argv")
    argv = [snapshot.canonicalize_text(str(value)) for value in raw_argv] if isinstance(raw_argv, list) else []

    normalized: dict[str, Any] = {}
    if argv:
        normalized["command_argv"] = argv

    command_binary = record.get("command_binary")
    if isinstance(command_binary, dict):
        normalized_command_binary = snapshot.canonicalize_value(
            {
                key: value
                for key, value in sorted(command_binary.items())
                if value is not None
            }
        )
        if normalized_command_binary:
            normalized["command_binary"] = normalized_command_binary

    cwd = record.get("invocation_cwd")
    if isinstance(cwd, str) and cwd:
        normalized["invocation_cwd"] = snapshot.canonicalize_text(cwd)

    runtime_env = record.get("runtime_env")
    if isinstance(runtime_env, dict):
        normalized_runtime_env = {
            key: snapshot.canonicalize_text(str(value)) if isinstance(value, str) else value
            for key, value in sorted(runtime_env.items())
            if value is not None
        }
        if normalized_runtime_env:
            normalized["runtime_env"] = normalized_runtime_env

    qmd_env = record.get("qmd_env")
    if isinstance(qmd_env, dict):
        normalized_qmd_env = {
            key: snapshot.canonicalize_text(str(value)) if isinstance(value, str) else value
            for key, value in sorted(qmd_env.items())
            if value is not None
        }
        if normalized_qmd_env:
            normalized["qmd_env"] = normalized_qmd_env

    return normalized


def normalized_command_argv(snapshot: Snapshot, argv: Any) -> list[str]:
    if not isinstance(argv, list):
        return []
    return [snapshot.canonicalize_text(str(value)) for value in argv]


def invocation_wrapper_summary_from_argv(raw_argv: list[str], effective_argv: list[str]) -> dict[str, Any]:
    if not raw_argv:
        return {}

    wrapper_program = raw_argv[0]

    if wrapper_program == "run_qmd_isolated":
        summary = {
            "kind": "run_qmd_isolated",
            "wrapper_program": wrapper_program,
        }
        if len(raw_argv) >= 3:
            summary["wrapped_program"] = raw_argv[2]
        return summary

    if wrapper_program == "env":
        assignment_keys: list[str] = []
        wrapped_program = None
        for value in raw_argv[1:]:
            if "=" in value and not value.startswith("="):
                assignment_keys.append(value.split("=", 1)[0])
                continue
            wrapped_program = value
            break

        summary = {
            "kind": "env",
            "wrapper_program": wrapper_program,
        }
        if assignment_keys:
            summary["assignment_keys"] = assignment_keys
        if wrapped_program:
            summary["wrapped_program"] = wrapped_program
        return summary

    if raw_argv == effective_argv or not effective_argv:
        return {
            "kind": "direct",
            "wrapper_program": wrapper_program,
        }

    summary = {
        "kind": "wrapped",
        "wrapper_program": wrapper_program,
    }
    if effective_argv:
        summary["wrapped_program"] = effective_argv[0]
    return summary


def invocation_wrapper_summary(snapshot: Snapshot, record: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(record, dict):
        return {}

    raw_argv = normalized_command_argv(
        snapshot,
        record.get("command_argv_raw") if record.get("command_argv_raw") is not None else record.get("command_argv"),
    )
    effective_argv = normalized_command_argv(
        snapshot,
        record.get("command_argv_effective") if record.get("command_argv_effective") is not None else record.get("command_argv"),
    )
    return invocation_wrapper_summary_from_argv(raw_argv, effective_argv)


def package_manifest_entry_is_behavior_input(path: str) -> bool:
    normalized_path = path.strip().lower()
    if not normalized_path:
        return False
    if normalized_path == "bin/qmd" or normalized_path.endswith("/qmd.js"):
        return True
    return any(
        marker in normalized_path
        for marker in (
            "prompt",
            "bootstrap",
            "template",
            "system",
            "hyde",
            "expand",
            "query",
        )
    )


def semantic_command_package_behavior_entries(package_root: dict[str, Any]) -> list[dict[str, Any]]:
    manifest = package_root.get("manifest")
    if not isinstance(manifest, list):
        return []

    behavior_entries = []
    for entry in manifest:
        if not isinstance(entry, dict):
            continue
        path = entry.get("path")
        if not isinstance(path, str) or not package_manifest_entry_is_behavior_input(path):
            continue
        semantic_entry = {
            key: entry[key]
            for key in ("path", "kind", "size_bytes", "sha256")
            if key in entry and entry.get(key) is not None
        }
        if semantic_entry:
            behavior_entries.append(semantic_entry)

    behavior_entries.sort(key=lambda item: str(item.get("path") or ""))
    return behavior_entries


def semantic_command_context(snapshot: Snapshot, record: dict[str, Any] | None) -> dict[str, Any]:
    normalized = canonical_command_context(snapshot, record)
    invocation_wrapper = invocation_wrapper_summary(snapshot, record)
    if invocation_wrapper:
        normalized["invocation_wrapper"] = invocation_wrapper
    qmd_env = normalized.get("qmd_env")
    if isinstance(qmd_env, dict):
        models_summary = snapshot.canonical_models_summary()
        semantic_models_target = models_summary.get("target") if isinstance(models_summary, dict) else None
        if isinstance(semantic_models_target, str) and semantic_models_target:
            qmd_env["shared_models_source"] = semantic_models_target
        elif qmd_env.get("shared_models_source") is None:
            qmd_env.pop("shared_models_source", None)
        if not qmd_env:
            normalized.pop("qmd_env", None)

    command_binary = normalized.get("command_binary")
    if isinstance(command_binary, dict):
        command_binary.pop("launcher_targets", None)
        package_roots = command_binary.get("package_roots")
        if isinstance(package_roots, list):
            semantic_package_roots = []
            for entry in package_roots:
                if not isinstance(entry, dict):
                    continue
                semantic_entry = {
                    key: entry[key]
                    for key in (
                        "root_path",
                        "canonical_root_path",
                        "package_name",
                        "package_version",
                        "package_json_sha256",
                    )
                    if entry.get(key) is not None
                }
                behavior_entries = semantic_command_package_behavior_entries(entry)
                if behavior_entries:
                    semantic_entry["behavior_entries"] = behavior_entries
                dependency_packages = entry.get("dependency_packages")
                if isinstance(dependency_packages, list):
                    semantic_dependencies = []
                    for dependency in dependency_packages:
                        if not isinstance(dependency, dict):
                            continue
                        semantic_dependency = {
                            key: dependency[key]
                            for key in (
                                "dependency_name",
                                "dependency_group",
                                "requested_version",
                                "resolved",
                                "root_path",
                                "canonical_root_path",
                                "package_name",
                                "package_version",
                                "package_json_sha256",
                            )
                            if key in dependency and dependency.get(key) is not None
                        }
                        if semantic_dependency:
                            semantic_dependencies.append(semantic_dependency)
                    if semantic_dependencies:
                        semantic_dependencies.sort(
                            key=lambda item: (
                                str(item.get("dependency_name") or ""),
                                str(item.get("dependency_group") or ""),
                                str(item.get("root_path") or ""),
                            )
                        )
                        semantic_entry["dependency_packages"] = semantic_dependencies
                if semantic_entry:
                    semantic_package_roots.append(semantic_entry)
            if semantic_package_roots:
                semantic_package_roots.sort(
                    key=lambda item: (
                        str(item.get("package_name") or ""),
                        str(item.get("root_path") or ""),
                    )
                )
                command_binary["package_roots"] = semantic_package_roots
            else:
                command_binary.pop("package_roots", None)
        if not command_binary:
            normalized.pop("command_binary", None)
            command_binary = None

    runtime_env = normalized.get("runtime_env")
    if not isinstance(runtime_env, dict):
        return normalized

    path_value = runtime_env.pop("PATH", None)
    if isinstance(path_value, str) and path_value:
        runtime_env["PATH_resolution"] = summarize_runtime_path_resolution(
            snapshot,
            path_value,
            command_binary if isinstance(command_binary, dict) else None,
        )

    if not runtime_env:
        normalized.pop("runtime_env", None)

    return normalized


def differing_value_paths(left: Any, right: Any, prefix: str = "") -> list[str]:
    if left == right:
        return []

    if isinstance(left, dict) and isinstance(right, dict):
        paths: list[str] = []
        for key in sorted(set(left) | set(right)):
            child_prefix = f"{prefix}.{key}" if prefix else str(key)
            paths.extend(differing_value_paths(left.get(key), right.get(key), child_prefix))
        return paths

    if isinstance(left, list) and isinstance(right, list):
        max_len = max(len(left), len(right))
        paths: list[str] = []
        for index in range(max_len):
            child_prefix = f"{prefix}[{index}]" if prefix else f"[{index}]"
            left_value = left[index] if index < len(left) else None
            right_value = right[index] if index < len(right) else None
            paths.extend(differing_value_paths(left_value, right_value, child_prefix))
        return paths

    return [prefix or "<root>"]


def entry_path_key(entry: Any) -> str:
    if isinstance(entry, dict):
        return str(entry.get("path") or "")
    if isinstance(entry, str):
        return entry
    return canonical_json(entry)


def differing_paths(left: list[Any], right: list[Any]) -> list[str]:
    left_by_path = {entry_path_key(entry): entry for entry in left}
    right_by_path = {entry_path_key(entry): entry for entry in right}
    paths = sorted(set(left_by_path) | set(right_by_path))
    return [path for path in paths if left_by_path.get(path) != right_by_path.get(path)]


def models_entry_diff_paths(left: dict[str, Any] | None, right: dict[str, Any] | None) -> list[str]:
    left_entries = left.get("entries") if isinstance(left, dict) else []
    right_entries = right.get("entries") if isinstance(right, dict) else []
    return differing_paths(
        left_entries if isinstance(left_entries, list) else [],
        right_entries if isinstance(right_entries, list) else [],
    )


def digest_text_if_present(text: str | None) -> str | None:
    if text is None:
        return None
    return sha256_text(text)


def typed_plan_hyde_text(row: dict[str, Any] | None) -> str | None:
    if not isinstance(row, dict):
        return None
    for step in row.get("query_plan") or []:
        if not isinstance(step, str):
            continue
        prefix, _, body = step.partition(":")
        if prefix.strip().lower() == "hyde":
            return body.strip()
    return None


def summarize_typed_plan_pair(left: dict[str, Any] | None, right: dict[str, Any] | None) -> dict[str, Any]:
    left_plan = [str(step) for step in ((left or {}).get("query_plan") or [])]
    right_plan = [str(step) for step in ((right or {}).get("query_plan") or [])]
    left_hyde = typed_plan_hyde_text(left)
    right_hyde = typed_plan_hyde_text(right)
    left_hash = (left or {}).get("hash")
    right_hash = (right or {}).get("hash")
    left_rowid = llm_cache_rowid(left)
    right_rowid = llm_cache_rowid(right)
    left_result_digest = (left or {}).get("result_digest")
    right_result_digest = (right or {}).get("result_digest")
    left_input_digest = llm_cache_preserved_input_digest(left or {})
    right_input_digest = llm_cache_preserved_input_digest(right or {})
    left_input_columns = llm_cache_preserved_input_columns(left)
    right_input_columns = llm_cache_preserved_input_columns(right)
    left_input_summary = llm_cache_preserved_input_summary(left)
    right_input_summary = llm_cache_preserved_input_summary(right)
    left_row_columns = llm_cache_row_columns(left)
    right_row_columns = llm_cache_row_columns(right)
    left_extra_columns = llm_cache_extra_columns(left)
    right_extra_columns = llm_cache_extra_columns(right)

    return {
        "hash_relation": relation(left_hash, right_hash),
        "rowid_relation": relation(left_rowid, right_rowid),
        "rowids": {
            "left": left_rowid,
            "right": right_rowid,
        },
        "result_digest_relation": relation(left_result_digest, right_result_digest),
        "same_hash_different_result_digest": bool(
            left_hash and right_hash and left_hash == right_hash and left_result_digest != right_result_digest
        ),
        "query_plan_first_divergence": first_divergence(left_plan, right_plan),
        "hyde_query_relation": relation(left_hyde, right_hyde),
        "preserved_input_capture": {
            "left": llm_cache_row_has_preserved_input(left),
            "right": llm_cache_row_has_preserved_input(right),
        },
        "preserved_input_capture_relation": relation(
            llm_cache_row_has_preserved_input(left),
            llm_cache_row_has_preserved_input(right),
        ),
        "preserved_input_digest_relation": relation(left_input_digest, right_input_digest),
        "preserved_input_columns_relation": relation(left_input_columns, right_input_columns),
        "preserved_input_summary_relation": relation(left_input_summary, right_input_summary),
        "preserved_input_briefs": {
            "left": llm_cache_preserved_input_summary_brief(left),
            "right": llm_cache_preserved_input_summary_brief(right),
        },
        "llm_cache_row_columns_relation": relation(left_row_columns, right_row_columns),
        "llm_cache_row_columns": {
            "left": left_row_columns,
            "right": right_row_columns,
        },
        "llm_cache_extra_columns_relation": relation(left_extra_columns, right_extra_columns),
        "llm_cache_extra_columns": {
            "left": left_extra_columns,
            "right": right_extra_columns,
        },
        "hyde_query_digest_relation": relation(
            digest_text_if_present(left_hyde),
            digest_text_if_present(right_hyde),
        ),
        "hyde_query_digests": {
            "left": digest_text_if_present(left_hyde),
            "right": digest_text_if_present(right_hyde),
        },
        "hyde_query_previews": {
            "left": preview_text(left_hyde),
            "right": preview_text(right_hyde),
        },
    }


def order_match_score(left: list[str], right: list[str]) -> int:
    score = 0
    for left_item, right_item in zip(left, right):
        if left_item != right_item:
            break
        score += 1
    return score


def typed_plan_signature_rows(snapshot: Snapshot) -> list[list[str]]:
    return [row["query_signature"] for row in snapshot.typed_plan_rows()]


def summarize_table_relation(*, left_raw: Any, right_raw: Any, left_canonical: Any, right_canonical: Any, left_shape: Any = None, right_shape: Any = None) -> dict[str, Any]:
    summary = {
        "raw_relation": relation(left_raw, right_raw),
        "raw_diff_paths": differing_value_paths(left_raw, right_raw),
        "canonical_relation": relation(left_canonical, right_canonical),
        "canonical_diff_paths": differing_value_paths(left_canonical, right_canonical),
    }
    summary["canonicalizes_raw_diff"] = bool(
        summary["raw_relation"] == "different"
        and summary["canonical_relation"] == "same"
    )

    if left_shape is not None or right_shape is not None:
        summary["shape_relation"] = relation(left_shape, right_shape)
        summary["shape_diff_paths"] = differing_value_paths(left_shape, right_shape)
        summary["shape_normalizes_canonical_diff"] = bool(
            summary["canonical_relation"] == "different"
            and summary["shape_relation"] == "same"
        )

    return summary


def summarize_named_table_relations(left: Snapshot, right: Snapshot, *, table_names: tuple[str, ...], shape_table_names: tuple[str, ...] = ()) -> dict[str, dict[str, Any]]:
    shape_table_name_set = set(shape_table_names)
    summaries: dict[str, dict[str, Any]] = {}
    for table_name in table_names:
        left_raw = left.raw_table_rows(table_name)
        right_raw = right.raw_table_rows(table_name)
        left_canonical = left.canonical_table_rows(table_name)
        right_canonical = right.canonical_table_rows(table_name)
        left_shape = None
        right_shape = None
        if table_name in shape_table_name_set:
            left_shape = left.strip_blob_digests(left_canonical)
            right_shape = right.strip_blob_digests(right_canonical)
        summaries[table_name] = summarize_table_relation(
            left_raw=left_raw,
            right_raw=right_raw,
            left_canonical=left_canonical,
            right_canonical=right_canonical,
            left_shape=left_shape,
            right_shape=right_shape,
        )
    return summaries


def summarize_relation_family(run_reports: list[dict[str, Any]], *, relation_key: str, diff_paths_key: str) -> dict[str, Any]:
    relation_groups: dict[str, list[str]] = {}
    diff_path_groups: dict[tuple[str, ...], list[str]] = {}

    for run in run_reports:
        relation_value = str(run.get(relation_key) or "<none>")
        relation_groups.setdefault(relation_value, []).append(run["run_label"])

        diff_paths = tuple(str(value) for value in (run.get(diff_paths_key) or []))
        diff_path_groups.setdefault(diff_paths, []).append(run["run_label"])

    exact_match_labels = [
        run["run_label"]
        for run in run_reports
        if run.get(relation_key) == "same"
    ]

    best_match = min(
        run_reports,
        key=lambda run: (
            0 if run.get(relation_key) == "same" else 1,
            len(run.get(diff_paths_key) or []),
            tuple(str(value) for value in (run.get(diff_paths_key) or [])),
            run["run_label"],
        ),
        default=None,
    )

    diff_path_families = [
        {
            "run_labels": labels,
            "diff_paths": list(diff_paths),
            "relation_values": sorted({
                str(run.get(relation_key) or "<none>")
                for run in run_reports
                if run["run_label"] in labels
            }),
        }
        for diff_paths, labels in sorted(
            diff_path_groups.items(),
            key=lambda item: (-len(item[1]), item[0], item[1]),
        )
    ]

    return {
        "exact_match_labels": exact_match_labels,
        "exact_match_present": bool(exact_match_labels),
        "best_match": {
            "run_label": best_match["run_label"],
            "relation": best_match.get(relation_key),
            "diff_paths": list(best_match.get(diff_paths_key) or []),
            "diff_path_count": len(best_match.get(diff_paths_key) or []),
        } if best_match else None,
        "relation_groups": relation_groups,
        "diff_path_families": diff_path_families,
        "all_runs_share_same_relation": len(relation_groups) <= 1,
        "all_runs_share_same_diff_paths": len(diff_path_groups) <= 1,
    }


def semantic_command_context_note(diff_paths: list[str], *, reset: bool = False) -> str:
    timing = "reset-time " if reset else ""
    if diff_paths == ["runtime_env.PATH"]:
        return (
            f"semantic command-context matches once {timing}PATH is reduced to command-resolution shape, "
            f"so the remaining raw {timing}PATH delta looks host-environment noise rather than a qmd behavior split."
        )

    if diff_paths and all(
        path.startswith("command_binary.qmd_expand_contract") for path in diff_paths
    ):
        joined = ", ".join(diff_paths)
        return (
            f"semantic command-context now narrows the remaining diff to captured qmd expand-contract fields at {joined}, "
            f"so installed qmd prompt/sampler settings remain a live {timing}producer-input lead rather than generic capture noise."
        )

    if diff_paths and all(
        path.startswith("command_binary.package_roots[") and ".behavior_entries" in path
        for path in diff_paths
    ):
        joined = ", ".join(diff_paths)
        return (
            f"semantic command-context now narrows the remaining diff to captured qmd package behavior files at {joined}, "
            f"so installed command-package code or prompt assets remain a live {timing}producer-input lead rather than generic capture noise."
        )

    if diff_paths:
        joined = ", ".join(diff_paths)
        return (
            f"semantic command-context also normalizes the canonical diff at {joined}, "
            f"so that {timing}command-context drift now looks like capture noise rather than a live qmd behavior split."
        )

    return (
        f"semantic command-context still matches after canonical {timing}command-context differences are normalized, "
        f"so the remaining {timing}drift looks like capture noise rather than a live qmd behavior split."
    )


def summarize_value_families(
    run_reports: list[dict[str, Any]],
    *,
    family_prefix: str,
    value_getter,
    preview_getter,
) -> dict[str, Any]:
    grouped_values: dict[str, dict[str, Any]] = {}

    for run in run_reports:
        value = value_getter(run)
        value_digest = digest_value(value)
        entry = grouped_values.setdefault(
            value_digest,
            {
                "value": value,
                "value_digest": value_digest,
                "run_labels": [],
            },
        )
        entry["run_labels"].append(run["run_label"])

    families: list[dict[str, Any]] = []
    run_to_family_id: dict[str, str] = {}
    families_by_id: dict[str, dict[str, Any]] = {}
    sorted_groups = sorted(
        grouped_values.values(),
        key=lambda item: (
            -len(item["run_labels"]),
            tuple(sorted(item["run_labels"])),
            canonical_json(item["value"]),
        ),
    )

    for index, group in enumerate(sorted_groups, start=1):
        family_id = f"{family_prefix}-{index}"
        run_labels = sorted(group["run_labels"])
        family = {
            "family_id": family_id,
            "run_labels": run_labels,
            "value": group["value"],
            "value_digest": group["value_digest"],
            "value_preview": preview_getter(group["value"]),
        }
        families.append(family)
        families_by_id[family_id] = family
        for run_label in run_labels:
            run_to_family_id[run_label] = family_id

    return {
        "families": families,
        "families_by_id": families_by_id,
        "run_to_family_id": run_to_family_id,
    }


def summarize_split_value_against_maintained_families(
    split_value: Any,
    maintained_runs: list[dict[str, Any]],
    *,
    family_prefix: str,
    value_getter,
    preview_getter,
) -> dict[str, Any]:
    maintained_families = summarize_value_families(
        maintained_runs,
        family_prefix=family_prefix,
        value_getter=value_getter,
        preview_getter=preview_getter,
    )
    split_value_digest = digest_value(split_value)
    exact_match_labels = sorted(
        str(run.get("run_label") or "<none>")
        for run in maintained_runs
        if digest_value(value_getter(run)) == split_value_digest
    )
    exact_family = next(
        (
            family
            for family in (maintained_families.get("families") or [])
            if family.get("value_digest") == split_value_digest
        ),
        None,
    )

    best_match = None
    if isinstance(split_value, list):
        best_match = summarize_split_sequence_against_maintained_runs(
            [str(value) for value in split_value],
            maintained_runs,
            value_getter=lambda run: [str(value) for value in (value_getter(run) or [])],
        ).get("best_match")
    elif isinstance(split_value, str):
        best_match = summarize_split_text_against_maintained_runs(
            split_value,
            maintained_runs,
            value_getter=lambda run: str(value_getter(run) or ""),
        ).get("best_match")

    return {
        "maintained_families": maintained_families,
        "split_value_digest": split_value_digest,
        "split_value_preview": preview_getter(split_value),
        "split_matches_any_maintained_run": exact_family is not None,
        "exact_match_labels": exact_match_labels or None,
        "exact_family_id": exact_family.get("family_id") if exact_family else None,
        "best_match": best_match,
    }


MAINTAINED_FAMILY_ALIGNMENT_TARGETS: tuple[tuple[str, str], ...] = (
    ("order", "final-order"),
    ("expansion_signature", "expansion-signature"),
    ("typed_plan_signature", "typed-plan-signature"),
)


MAINTAINED_DEFAULT_CONTROL_TOOLS = (
    "qmd-default",
    "qmd-null-stdin",
    "qmd-null-stdin-pipe",
    "qmd-same-workspace-rerun",
    "qmd-llm-cache-reset-rerun",
)


SEMANTIC_COMMAND_CONTEXT_FOCUS_PATHS = (
    "qmd_env.shared_models_env",
    "runtime_env.PWD",
    "runtime_env.HOME",
    "runtime_env.XDG_CONFIG_HOME",
    "runtime_env.XDG_DATA_HOME",
    "runtime_env.XDG_STATE_HOME",
    "runtime_env.XDG_CACHE_HOME",
    "runtime_env.WSL_DISTRO_NAME",
    "runtime_env.WSL_INTEROP",
    "runtime_env.STDIN_CONTEXT",
    "runtime_env.STDOUT_CONTEXT",
    "runtime_env.STDERR_CONTEXT",
    "invocation_wrapper.kind",
    "command_binary.qmd_expand_contract.sha256",
    "command_binary.qmd_expand_contract.sampling.explicit_seed",
)

SEMANTIC_COMMAND_CONTEXT_MISSING_VALUE = {"__semantic_command_context_missing__": True}


def semantic_command_context_focus_value(context: Any, path: str) -> Any:
    current = context
    for segment in path.split("."):
        if not isinstance(current, dict) or segment not in current:
            return SEMANTIC_COMMAND_CONTEXT_MISSING_VALUE
        current = current.get(segment)
    return current


def preview_semantic_command_context_focus_value(value: Any) -> str:
    if value == SEMANTIC_COMMAND_CONTEXT_MISSING_VALUE:
        return "<missing>"
    if value is None:
        return "<null>"
    if isinstance(value, str):
        return preview_text(value) or "<empty>"
    return preview_text(canonical_json(value)) or "<none>"


def semantic_command_context_focus_status(
    *,
    split_value: Any,
    maintained_families: list[dict[str, Any]],
    split_matches_any_maintained_run: bool,
) -> tuple[str, str]:
    split_missing = split_value == SEMANTIC_COMMAND_CONTEXT_MISSING_VALUE
    all_maintained_missing = bool(maintained_families) and all(
        family.get("value") == SEMANTIC_COMMAND_CONTEXT_MISSING_VALUE
        for family in maintained_families
    )
    all_maintained_share_same_value = len(maintained_families) == 1

    if split_missing and all_maintained_missing:
        return ("absent", "absent-both")
    if split_matches_any_maintained_run and all_maintained_share_same_value:
        return ("equal", "same-value")
    if split_missing:
        return ("partitioning", "split-missing-maintained-present")
    if all_maintained_missing:
        return ("partitioning", "split-present-maintained-missing")
    if split_matches_any_maintained_run:
        return ("partitioning", "maintained-family-partitioning")
    return ("partitioning", "split-own-value")


def summarize_semantic_command_context_focus_paths(
    split_context: dict[str, Any],
    maintained_runs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    focus_summaries: list[dict[str, Any]] = []
    for path in SEMANTIC_COMMAND_CONTEXT_FOCUS_PATHS:
        split_value = semantic_command_context_focus_value(split_context, path)
        summary = summarize_split_value_against_maintained_families(
            split_value,
            maintained_runs,
            family_prefix="semantic-command-context-focus-" + re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-"),
            value_getter=lambda run, key_path=path: semantic_command_context_focus_value(
                run.get("semantic_command_context"),
                key_path,
            ),
            preview_getter=preview_semantic_command_context_focus_value,
        )
        maintained_families = (summary.get("maintained_families") or {}).get("families") or []
        disposition, status = semantic_command_context_focus_status(
            split_value=split_value,
            maintained_families=maintained_families,
            split_matches_any_maintained_run=bool(summary.get("split_matches_any_maintained_run")),
        )
        focus_summaries.append(
            {
                **summary,
                "path": path,
                "disposition": disposition,
                "status": status,
                "all_maintained_share_same_value": len(maintained_families) == 1,
                "maintained_family_count": len(maintained_families),
            }
        )
    return focus_summaries


def preview_sequence_value(value: Any) -> str:
    if value is None:
        return "<none>"
    if isinstance(value, (list, tuple)):
        items = [str(item) for item in value if str(item).strip()]
        return preview_text(" | ".join(items)) or "<none>"
    return preview_text(str(value)) or "<none>"


def preview_scalar_value(value: Any) -> str:
    if value is None:
        return "<none>"
    return preview_text(str(value)) or "<none>"


def preview_llm_cache_preserved_input_inventory(value: Any) -> str:
    if not isinstance(value, dict):
        return "<none>"

    columns = [str(item) for item in (value.get("columns") or []) if str(item)]
    parts = [
        f"rows={value.get('row_count', 0)}",
        f"digests={value.get('digest_count', 0)}",
        "columns=" + (",".join(columns) if columns else "<none>"),
    ]
    signature = str(value.get("signature") or "")
    if signature:
        parts.append(f"signature={signature[:12]}")
    return "; ".join(parts)


def first_non_assignment_program(argv: list[Any] | None) -> str | None:
    if not isinstance(argv, list):
        return None
    wrapper = argv[0] if argv and isinstance(argv[0], str) else None
    for index, value in enumerate(argv):
        if not isinstance(value, str):
            continue
        if index == 0 and value in {"env", "run_qmd_isolated"}:
            continue
        if wrapper == "run_qmd_isolated" and index == 1:
            continue
        if "=" in value and not value.startswith("="):
            continue
        return value
    return None


def load_maintained_default_control_runs(report_dir: pathlib.Path) -> list[dict[str, Any]]:
    control_runs: list[dict[str, Any]] = []
    tool_rank = {tool: index for index, tool in enumerate(MAINTAINED_DEFAULT_CONTROL_TOOLS)}

    qmd_contract_by_program: dict[str, dict[str, Any]] = {}
    records: list[dict[str, Any]] = []
    for line in (report_dir / "probe-results.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        records.append(record)
        command_binary = record.get("command_binary")
        if not isinstance(command_binary, dict):
            continue
        qmd_expand_contract = command_binary.get("qmd_expand_contract")
        program = command_binary.get("program")
        if isinstance(program, str) and program and isinstance(qmd_expand_contract, dict):
            qmd_contract_by_program[program] = qmd_expand_contract

    for record in records:
        tool = record.get("tool")
        if tool not in MAINTAINED_DEFAULT_CONTROL_TOOLS or record.get("mode") != "default":
            continue

        runtime_env = record.get("runtime_env")
        qmd_env = record.get("qmd_env")
        command_binary = record.get("command_binary")
        semantic_command_context: dict[str, Any] = {}
        if isinstance(runtime_env, dict):
            semantic_command_context["runtime_env"] = {
                str(key): value
                for key, value in sorted((runtime_env or {}).items())
                if value is not None
            }
        if isinstance(qmd_env, dict):
            semantic_qmd_env = {
                "shared_models_env": qmd_env.get("shared_models_env")
            }
            semantic_qmd_env = {
                str(key): value for key, value in semantic_qmd_env.items() if value is not None
            }
            if semantic_qmd_env:
                semantic_command_context["qmd_env"] = semantic_qmd_env
        qmd_expand_contract = command_binary.get("qmd_expand_contract") if isinstance(command_binary, dict) else None
        if not isinstance(qmd_expand_contract, dict):
            qmd_program = first_non_assignment_program(record.get("command_argv_effective") or record.get("command_argv_raw"))
            if isinstance(qmd_program, str):
                qmd_expand_contract = qmd_contract_by_program.get(qmd_program)
        if isinstance(qmd_expand_contract, dict):
            semantic_command_context["command_binary"] = {
                "qmd_expand_contract": qmd_expand_contract
            }

        invocation_wrapper = invocation_wrapper_summary_from_argv(
            [str(value) for value in (record.get("command_argv_raw") or record.get("command_argv") or [])],
            [str(value) for value in (record.get("command_argv_effective") or record.get("command_argv") or [])],
        )
        if invocation_wrapper:
            semantic_command_context["invocation_wrapper"] = invocation_wrapper

        control_runs.append(
            {
                "run_label": str(tool),
                "tool": str(tool),
                "order": [str(value) for value in (record.get("normalized_files") or [])],
                "query_count": record.get("query_count"),
                "query_document_signature": query_document_signature_from_run(record),
                "semantic_command_context": semantic_command_context,
            }
        )

    control_runs.sort(key=lambda run: (tool_rank.get(str(run.get("tool")), len(tool_rank)), str(run.get("tool") or "")))
    return control_runs


MAINTAINED_DEFAULT_CONTROL_TARGET_FAMILIES: tuple[tuple[str, str], ...] = (
    ("order", "final-order"),
    ("query_count", "query-count"),
    ("query_document_signature", "replay-query"),
    ("query_document_second_query", "replay-query-#2"),
)


def annotate_value_families_with_target_families(
    families: list[dict[str, Any]],
    *,
    target_families: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    annotated_families = []
    for family in families:
        annotated_family = dict(family)
        for family_name, summary in target_families.items():
            family_ids = sorted(
                {
                    str(summary.get("run_to_family_id", {}).get(run_label))
                    for run_label in (family.get("run_labels") or [])
                    if summary.get("run_to_family_id", {}).get(run_label) is not None
                }
            )
            annotated_family[f"{family_name}_family_ids"] = family_ids
        annotated_families.append(annotated_family)
    return annotated_families


def summarize_split_value_with_target_families(
    split_value: Any,
    maintained_runs: list[dict[str, Any]],
    *,
    family_prefix: str,
    value_getter,
    preview_getter,
    target_families: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    summary = summarize_split_value_against_maintained_families(
        split_value,
        maintained_runs,
        family_prefix=family_prefix,
        value_getter=value_getter,
        preview_getter=preview_getter,
    )
    maintained_summary = summary.get("maintained_families") or {}
    annotated_families = annotate_value_families_with_target_families(
        (maintained_summary.get("families") or []),
        target_families=target_families,
    )
    annotated_families_by_id = {
        str(family.get("family_id") or "<none>"): family for family in annotated_families
    }
    exact_family_id = str(summary.get("exact_family_id") or "")
    exact_family = annotated_families_by_id.get(exact_family_id) if exact_family_id else None

    return {
        **summary,
        "maintained_families": {
            "families": annotated_families,
            "families_by_id": annotated_families_by_id,
            "run_to_family_id": maintained_summary.get("run_to_family_id") or {},
        },
        "maintained_family_alignment": {
            family_name: summarize_family_alignment(
                annotated_families,
                target_family_ids_key=f"{family_name}_family_ids",
                target_families=target_summary.get("families") or [],
            )
            for family_name, target_summary in target_families.items()
        },
        "all_maintained_share_same_value": len(annotated_families) <= 1,
        "exact_target_family_ids": {
            family_name: (exact_family or {}).get(f"{family_name}_family_ids") or None
            for family_name in target_families
        },
    }


def summarize_maintained_default_control_focus_paths(
    control_runs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not control_runs:
        return []

    control_target_families = {
        "order": summarize_value_families(
            control_runs,
            family_prefix="maintained-control-order-family",
            value_getter=lambda run: run.get("order") or [],
            preview_getter=preview_sequence_value,
        ),
        "query_count": summarize_value_families(
            control_runs,
            family_prefix="maintained-control-query-count-family",
            value_getter=lambda run: run.get("query_count"),
            preview_getter=preview_scalar_value,
        ),
        "query_document_signature": summarize_value_families(
            control_runs,
            family_prefix="maintained-control-replay-query-family",
            value_getter=query_document_signature_from_run,
            preview_getter=preview_sequence_value,
        ),
        "query_document_second_query": summarize_value_families(
            control_runs,
            family_prefix="maintained-control-replay-query-second-query-family",
            value_getter=query_document_second_query_from_run,
            preview_getter=preview_scalar_value,
        ),
    }

    focus_summaries: list[dict[str, Any]] = []
    for path in SEMANTIC_COMMAND_CONTEXT_FOCUS_PATHS:
        family_summary = summarize_value_families(
            control_runs,
            family_prefix="maintained-control-focus-" + re.sub(r"[^a-z0-9]+", "-", path.lower()).strip("-"),
            value_getter=lambda run, key_path=path: semantic_command_context_focus_value(
                run.get("semantic_command_context"),
                key_path,
            ),
            preview_getter=preview_semantic_command_context_focus_value,
        )
        families = annotate_value_families_with_target_families(
            (family_summary.get("families") or []),
            target_families=control_target_families,
        )
        focus_summaries.append(
            {
                "path": path,
                "families": families,
                "family_count": len(families),
                "all_controls_share_same_value": len(families) == 1,
                "control_family_alignment": {
                    family_name: summarize_family_alignment(
                        families,
                        target_family_ids_key=f"{family_name}_family_ids",
                        target_families=summary.get("families") or [],
                    )
                    for family_name, summary in control_target_families.items()
                },
            }
        )

    return focus_summaries


def family_record_for_run(
    family_summary: dict[str, Any] | None,
    run_label: str | None,
) -> dict[str, Any] | None:
    if not isinstance(family_summary, dict) or not run_label:
        return None

    families = family_summary.get("families") or []
    run_to_family_id = family_summary.get("run_to_family_id") or {}
    family_id = run_to_family_id.get(run_label)
    if family_id is not None:
        family_id = str(family_id)
        for family in families:
            if str(family.get("family_id") or "") == family_id:
                return family if isinstance(family, dict) else None

    for family in families:
        if not isinstance(family, dict):
            continue
        if run_label in {str(value) for value in (family.get("run_labels") or [])}:
            return family

    return None


def family_record_for_id(
    family_summary: dict[str, Any] | None,
    family_id: str | None,
) -> dict[str, Any] | None:
    if not isinstance(family_summary, dict) or not family_id:
        return None

    for family in family_summary.get("families") or []:
        if not isinstance(family, dict):
            continue
        if str(family.get("family_id") or "") == str(family_id):
            return family

    return None


def summarize_branch_selector_best_matches(report: dict[str, Any]) -> dict[str, Any]:
    best_matches = report.get("best_matches") or {}
    maintained_family_summary = report.get("maintained_family_summary") or {}
    cache_reset = report.get("cache_reset") or {}
    cache_reset_best_matches = cache_reset.get("best_matches") or {}
    cache_reset_family_summary = cache_reset.get("maintained_family_summary") or {}

    entries: list[dict[str, Any]] = []
    family_keys_seen: set[tuple[str, ...]] = set()

    surfaces = (
        ("default-order", best_matches.get("order") or {}, maintained_family_summary.get("order") or {}),
        ("replay-query", best_matches.get("query_document_signature") or {}, maintained_family_summary.get("query_document_signature") or {}),
        ("default-typed-plan", best_matches.get("typed_plan_signature") or {}, maintained_family_summary.get("typed_plan_signature") or {}),
        ("cache-reset-order", cache_reset_best_matches.get("reset_order") or {}, cache_reset_family_summary.get("reset_order") or {}),
        ("cache-reset-typed-plan", cache_reset_best_matches.get("reset_typed_plan_signature") or {}, cache_reset_family_summary.get("reset_typed_plan_signature") or {}),
    )

    for surface, best_match, family_summary in surfaces:
        if not isinstance(best_match, dict):
            continue
        run_label = str(best_match.get("run_label") or "").strip()
        if not run_label:
            continue
        family_record = family_record_for_run(family_summary, run_label) or {}
        family_id = family_record.get("family_id")
        family_run_labels = sorted(str(value) for value in (family_record.get("run_labels") or []) if value is not None)
        if not family_run_labels:
            family_run_labels = [run_label]
        family_key = tuple(family_run_labels)
        family_keys_seen.add(family_key)
        entries.append(
            {
                "surface": surface,
                "run_label": run_label,
                "family_id": str(family_id) if family_id is not None else None,
                "family_run_labels": family_run_labels,
                "family_value_preview": family_record.get("value_preview"),
            }
        )

    return {
        "entries": entries,
        "unique_family_count": len(family_keys_seen),
        "has_conflicting_families": len(family_keys_seen) > 1,
    }


def summarize_branch_selector_seam_buckets(
    *,
    surface_summaries: list[dict[str, Any]],
    query_two_alignment: dict[str, Any],
    replay_order_default_order_query_two_correlation: dict[str, Any],
    default_order_query_two_correlation: dict[str, Any],
    default_order_query_two_reset_order_correlation: dict[str, Any],
    reset_order_default_order_query_two_correlation: dict[str, Any],
    runtime_env_default_order_query_two_correlation: dict[str, Any],
    query_two_later_query_fanout: dict[str, Any],
    query_two_later_query_order_family_fanout: dict[str, Any],
    query_two_later_query_reset_query_two_fanout: dict[str, Any],
    query_two_later_query_reset_query_two_reset_order_fanout: dict[str, Any],
    query_two_later_query_reset_branch_coupling: dict[str, Any],
) -> list[dict[str, Any]]:
    surface_summary_by_key = {
        str(summary.get("surface_key") or "missing"): summary for summary in surface_summaries
    }

    def varying_surface_evidence(surface_key: str, label: str) -> str | None:
        summary = surface_summary_by_key.get(surface_key) or {}
        if not summary or summary.get("all_bundles_same_state"):
            return None
        state_count = int(summary.get("state_count") or len(summary.get("states") or []))
        return f"{state_count} same-path {label} states across split bundles"

    def bucket(bucket_key: str, label: str, evidence: list[str]) -> dict[str, Any]:
        is_open = bool(evidence)
        return {
            "bucket_key": bucket_key,
            "label": label,
            "status": "open" if is_open else "closed",
            "is_open": is_open,
            "blocking_runtime_retarget": is_open,
            "evidence": evidence,
        }

    default_order_evidence = [
        evidence
        for evidence in [
            varying_surface_evidence("default_order", "default-order"),
            (
                "shared default-order state still fans out across conflicting query-#2 branches"
                if default_order_query_two_correlation.get("shared_default_order_state_fanout_present")
                else None
            ),
            (
                "shared qmd replay-order state still spans conflicting default-order/query-#2 states"
                if replay_order_default_order_query_two_correlation.get(
                    "shared_replay_order_state_default_order_query_two_fanout_present"
                )
                else None
            ),
            (
                "shared runtime-env focus still spans conflicting default-order/query-#2 states"
                if runtime_env_default_order_query_two_correlation.get(
                    "shared_runtime_env_state_default_order_query_two_fanout_present"
                )
                else None
            ),
        ]
        if evidence is not None
    ]

    replay_order_evidence = [
        evidence
        for evidence in [
            varying_surface_evidence("replay_order", "qmd replay-order"),
        ]
        if evidence is not None
    ]

    reset_order_evidence = [
        evidence
        for evidence in [
            varying_surface_evidence("reset_order", "cache-reset-order"),
            (
                "shared cache-reset order still spans conflicting default-order/query-#2 states"
                if reset_order_default_order_query_two_correlation.get(
                    "shared_reset_order_state_default_order_query_two_fanout_present"
                )
                else None
            ),
            (
                "shared default-order state still fans out across conflicting cache-reset-order states"
                if default_order_query_two_reset_order_correlation.get(
                    "shared_default_order_state_query_two_reset_order_fanout_present"
                )
                else None
            ),
            (
                "aligned later-query family still keeps default/replay fixed while cache-reset order fans out"
                if query_two_later_query_order_family_fanout.get(
                    "shared_query_two_later_query_state_reset_only_order_fanout_present"
                )
                else None
            ),
            (
                "aligned later-query family still keeps cache-reset query #2 fixed while cache-reset order fans out"
                if query_two_later_query_reset_query_two_reset_order_fanout.get(
                    "shared_query_two_later_query_reset_query_two_state_reset_order_fanout_present"
                )
                else None
            ),
            (
                "aligned later-query family still splits into coupled cache-reset query-#2/order branches"
                if query_two_later_query_reset_branch_coupling.get(
                    "shared_query_two_later_query_state_reset_branch_order_coupled_present"
                )
                else None
            ),
            (
                "aligned later-query family still fans out across cache-reset query #2 branches"
                if query_two_later_query_reset_query_two_fanout.get(
                    "shared_query_two_later_query_state_reset_query_two_fanout_present"
                )
                else None
            ),
        ]
        if evidence is not None
    ]

    query_two_evidence = []
    if not query_two_alignment.get("all_bundles_same_state"):
        state_count = int(query_two_alignment.get("state_count") or len(query_two_alignment.get("states") or []))
        query_two_evidence.append(
            f"{state_count} internally aligned query-#2 states still fan out across split bundles"
        )
    if query_two_alignment.get("non_exact_maintained_query_two_family_state_present"):
        query_two_evidence.append(
            "at least one aligned query-#2 branch still only best-matches maintained query-#2 families"
        )

    later_query_evidence = [
        evidence
        for evidence in [
            (
                "shared query-#2 state still fans out across later query-count or post-query-#2 tails"
                if query_two_later_query_fanout.get("shared_query_two_state_later_query_fanout_present")
                else None
            ),
            (
                "shared query-#2 state already splits at the first post-query-#2 query"
                if query_two_later_query_fanout.get("shared_query_two_state_later_query_branch_fanout_present")
                else None
            ),
            (
                "shared query-#2 state keeps the first later query aligned but still drifts deeper in the tail"
                if query_two_later_query_fanout.get("shared_query_two_state_deeper_later_query_fanout_present")
                else None
            ),
            (
                "shared query-#2 state still keeps query-count fixed while later tails drift"
                if query_two_later_query_fanout.get("shared_query_two_state_tail_only_later_query_fanout_present")
                else None
            ),
        ]
        if evidence is not None
    ]

    return [
        bucket("default_order", "default order", default_order_evidence),
        bucket("replay_order", "replay order", replay_order_evidence),
        bucket("after_reset_order", "after-reset order", reset_order_evidence),
        bucket("query_two", "query-#2", query_two_evidence),
        bucket("later_query_drift", "later-query drift", later_query_evidence),
    ]


COMPATIBILITY_TARGET_BUCKET_LABELS = {
    "default_order": "default order",
    "replay_order": "replay order",
    "after_reset_order": "after-reset order",
    "query_two": "query-#2",
    "later_query_drift": "later-query drift",
}

COMPATIBILITY_TARGET_BUCKET_ORDER = tuple(COMPATIBILITY_TARGET_BUCKET_LABELS)
COMPATIBILITY_TARGET_CONTINUITY_FOCUS_BUCKET_KEYS = (
    "default_order",
    "query_two",
)
COMPATIBILITY_TARGET_READY_CANDIDATE_STATUSES = {"stable", "dominant"}


def compatibility_target_bucket_label(bucket_key: str | None) -> str:
    normalized_bucket_key = str(bucket_key or "<none>")
    return COMPATIBILITY_TARGET_BUCKET_LABELS.get(normalized_bucket_key, normalized_bucket_key)


def order_compatibility_target_bucket_keys(bucket_keys: Iterable[str] | None) -> list[str]:
    normalized_bucket_keys: list[str] = []
    seen: set[str] = set()
    for bucket_key in bucket_keys or []:
        normalized_bucket_key = str(bucket_key or "").strip()
        if not normalized_bucket_key or normalized_bucket_key in seen:
            continue
        normalized_bucket_keys.append(normalized_bucket_key)
        seen.add(normalized_bucket_key)

    order_index = {
        bucket_key: index for index, bucket_key in enumerate(COMPATIBILITY_TARGET_BUCKET_ORDER)
    }
    return sorted(
        normalized_bucket_keys,
        key=lambda bucket_key: (order_index.get(bucket_key, len(order_index)), bucket_key),
    )


def summarize_compatibility_target_bucket_key_overlap(
    bucket_keys: Iterable[str] | None,
    other_bucket_keys: Iterable[str] | None,
) -> list[str]:
    normalized_bucket_keys = order_compatibility_target_bucket_keys(bucket_keys)
    other_bucket_key_set = {
        str(bucket_key or "").strip()
        for bucket_key in (other_bucket_keys or [])
        if str(bucket_key or "").strip()
    }
    return [
        bucket_key for bucket_key in normalized_bucket_keys if bucket_key in other_bucket_key_set
    ]


def summarize_compatibility_target_bucket_key_difference(
    bucket_keys: Iterable[str] | None,
    excluded_bucket_keys: Iterable[str] | None,
) -> list[str]:
    normalized_bucket_keys = order_compatibility_target_bucket_keys(bucket_keys)
    excluded_bucket_key_set = {
        str(bucket_key or "").strip()
        for bucket_key in (excluded_bucket_keys or [])
        if str(bucket_key or "").strip()
    }
    return [
        bucket_key
        for bucket_key in normalized_bucket_keys
        if bucket_key not in excluded_bucket_key_set
    ]


def normalize_runtime_blocking_bucket_details(
    details: Iterable[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    normalized_details: list[dict[str, Any]] = []
    seen_bucket_keys: set[str] = set()
    for detail in details or []:
        if not isinstance(detail, dict):
            continue
        bucket_key = str(detail.get("bucket_key") or "").strip()
        if not bucket_key or bucket_key in seen_bucket_keys:
            continue
        seen_bucket_keys.add(bucket_key)
        evidence = [
            str(item).strip()
            for item in (detail.get("evidence") or [])
            if str(item).strip()
        ]
        normalized_details.append(
            {
                "bucket_key": bucket_key,
                "label": str(
                    detail.get("label")
                    or detail.get("bucket_label")
                    or compatibility_target_bucket_label(bucket_key)
                ),
                "evidence": evidence,
            }
        )

    order_index = {
        bucket_key: index for index, bucket_key in enumerate(COMPATIBILITY_TARGET_BUCKET_ORDER)
    }
    return sorted(
        normalized_details,
        key=lambda detail: (
            order_index.get(str(detail.get("bucket_key") or ""), len(order_index)),
            str(detail.get("bucket_key") or ""),
        ),
    )


def render_runtime_blocking_bucket_review_lines(
    details: Iterable[dict[str, Any]] | None,
    *,
    bucket_keys: Iterable[str] | None = None,
) -> list[str]:
    normalized_details = normalize_runtime_blocking_bucket_details(details)
    detail_by_bucket_key = {
        str(detail.get("bucket_key") or ""): detail for detail in normalized_details
    }
    ordered_bucket_keys = order_compatibility_target_bucket_keys(
        bucket_keys if bucket_keys is not None else detail_by_bucket_key
    )
    rendered_lines: list[str] = []
    for bucket_key in ordered_bucket_keys:
        detail = detail_by_bucket_key.get(bucket_key)
        if not detail:
            continue
        label = str(detail.get("label") or compatibility_target_bucket_label(bucket_key)).strip()
        evidence = [
            str(item).strip()
            for item in (detail.get("evidence") or [])
            if str(item).strip()
        ]
        if evidence:
            rendered_lines.append(f"{bucket_key}={label} ({'; '.join(evidence)})")
        else:
            rendered_lines.append(f"{bucket_key}={label}")
    return rendered_lines


def render_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
    changed_bucket_transition_summary_map: dict[str, str] | None,
    *,
    bucket_keys: Iterable[str] | None = None,
) -> list[str]:
    changed_bucket_transition_summary_map = changed_bucket_transition_summary_map or {}
    ordered_bucket_keys = order_compatibility_target_bucket_keys(
        bucket_keys if bucket_keys is not None else changed_bucket_transition_summary_map
    )
    rendered_lines: list[str] = []
    for bucket_key in ordered_bucket_keys:
        summary = str(changed_bucket_transition_summary_map.get(bucket_key) or "").strip()
        if not summary:
            continue
        rendered_lines.append(f"{bucket_key}={summary}")
    return rendered_lines


def render_surface_list(items: list[str]) -> str:
    items = [str(item) for item in items if str(item)]
    if not items:
        return "<none>"
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f", and {items[-1]}"


def summarize_branch_selector_family_decision_memo(
    *,
    seam_buckets: list[dict[str, Any]],
    notes: list[str],
) -> dict[str, Any]:
    open_bucket_labels = [str(bucket.get("label") or "<none>") for bucket in seam_buckets if bucket.get("is_open")]
    maintained_evidence_notes = [
        str(note) for note in notes if isinstance(note, str) and "maintained" in note.lower()
    ]
    branch_fanout_present = bool(open_bucket_labels)
    maintained_control_drift_present = bool(maintained_evidence_notes)

    if branch_fanout_present and maintained_control_drift_present:
        classification = "mixed-case"
        summary = (
            "same-path sibling reruns still fan out across "
            + render_surface_list(open_bucket_labels)
            + " while maintained-family/control drift is also still visible"
        )
        next_action = (
            "freeze the canonical compatible lane and keep smart-query behavior fixed until one mismatch survives the checked qmd default/replay/reset family without sibling branch flips"
        )
    elif branch_fanout_present:
        classification = "qmd-branch-fanout"
        summary = (
            "same-path sibling reruns still fan out across "
            + render_surface_list(open_bucket_labels)
            + ", so a single smart-query retarget is not yet justified"
        )
        next_action = (
            "keep smart-query behavior fixed and continue narrowing the checked qmd family until one persistent mismatch remains"
        )
    elif maintained_control_drift_present:
        classification = "maintained-control-drift"
        summary = (
            "the same-path family is now stable across the tracked branch buckets, but maintained-family/control drift is still visible in the surviving evidence"
        )
        next_action = (
            "treat the maintained control as the active residual and avoid retargeting smart-query until that control-side drift is resolved or explicitly narrowed"
        )
    else:
        classification = "deterministic-smart-query-bug"
        summary = (
            "the checked same-path family is stable across the tracked qmd default/replay/reset/query-#2/later-query buckets, so a remaining mismatch is a candidate deterministic smart-query bug"
        )
        next_action = (
            "inspect the surviving persistent mismatch directly and only then consider a focused smart-query retarget"
        )

    return {
        "classification": classification,
        "open_bucket_labels": open_bucket_labels,
        "maintained_control_drift_present": maintained_control_drift_present,
        "summary": summary,
        "next_action": next_action,
        "evidence_notes": maintained_evidence_notes[:3],
    }


def summarize_branch_selector_runtime_retarget_gate(
    *,
    seam_buckets: list[dict[str, Any]],
    family_decision_memo: dict[str, Any],
) -> dict[str, Any]:
    blocking_buckets = [bucket for bucket in seam_buckets if bucket.get("blocking_runtime_retarget")]
    blocking_bucket_keys = [str(bucket.get("bucket_key") or "<none>") for bucket in blocking_buckets]
    blocking_bucket_labels = [str(bucket.get("label") or "<none>") for bucket in blocking_buckets]
    blocking_bucket_details = normalize_runtime_blocking_bucket_details(
        {
            "bucket_key": bucket.get("bucket_key"),
            "label": bucket.get("label"),
            "evidence": bucket.get("evidence") or [],
        }
        for bucket in blocking_buckets
    )
    blocking_bucket_review_lines = render_runtime_blocking_bucket_review_lines(
        blocking_bucket_details
    )
    allow_runtime_retarget = not blocking_buckets
    status = "ready_for_persistent_mismatch_review" if allow_runtime_retarget else "blocked_by_branch_fanout"
    if allow_runtime_retarget:
        summary = (
            "no tracked same-path seam bucket is still branch-flipping across the checked family; a remaining mismatch may now be reviewed as a persistent retarget candidate"
        )
    else:
        summary = (
            "same-path sibling reruns still fan out across "
            + render_surface_list(blocking_bucket_labels)
            + ", so runtime retargeting stays blocked"
        )
    return {
        "status": status,
        "allow_runtime_retarget": allow_runtime_retarget,
        "blocking_bucket_keys": blocking_bucket_keys,
        "blocking_bucket_labels": blocking_bucket_labels,
        "blocking_bucket_details": blocking_bucket_details,
        "blocking_bucket_review_lines": blocking_bucket_review_lines,
        "required_condition": (
            "one mismatch must survive the checked qmd default/replay/reset family without sibling branch flips before smart-query behavior is retargeted"
        ),
        "summary": summary,
        "family_classification": family_decision_memo.get("classification"),
    }


def summarize_branch_selector_compatibility_target_narrowing_candidate_from_surface_summary(
    summary: dict[str, Any] | None,
) -> dict[str, Any]:
    summary = summary or {}
    label = str(summary.get("label") or "<none>")
    state_count = int(summary.get("state_count") or len(summary.get("states") or []))
    dominant_state_label = summary.get("dominant_state_label")
    if isinstance(dominant_state_label, str):
        dominant_state_label = dominant_state_label.strip() or None
    elif dominant_state_label is not None:
        dominant_state_label = str(dominant_state_label).strip() or None
    else:
        dominant_state_label = None
    dominant_state_label_preview = summary.get("dominant_state_label_preview")
    if isinstance(dominant_state_label_preview, str):
        dominant_state_label_preview = dominant_state_label_preview.strip() or None
    else:
        dominant_state_label_preview = None
    dominant_state_bundle_count = int(summary.get("dominant_state_bundle_count") or 0)
    top_state_bundle_count = int(summary.get("top_state_bundle_count") or dominant_state_bundle_count)
    top_state_tie_count = int(summary.get("top_state_tie_count") or 0)
    states = summary.get("states") or []

    if state_count <= 0:
        return {
            "bucket_label": label,
            "status": "unavailable",
            "state_label": None,
            "state_label_preview": None,
            "bundle_count": 0,
            "summary": f"{label} has no surfaced bundle states yet",
            "next_action": f"refresh surfaced {label} bundle states before narrowing this seam",
        }

    if state_count == 1:
        state = states[0] if states else {}
        state_label = str(
            state.get("state_label")
            or dominant_state_label
            or dominant_state_label_preview
            or "<none>"
        )
        bundle_count = len(state.get("bundle_labels") or []) or dominant_state_bundle_count or top_state_bundle_count
        state_label_preview = preview_text(state_label, limit=96) or state_label
        return {
            "bucket_label": label,
            "status": "stable",
            "state_label": state_label,
            "state_label_preview": state_label_preview,
            "bundle_count": bundle_count,
            "summary": f"{label} is already stable on {state_label_preview}",
            "next_action": f"carry {label} forward on its stable representative state {state_label_preview}",
        }

    if (dominant_state_label or dominant_state_label_preview) and dominant_state_bundle_count > 0:
        state_label = dominant_state_label or dominant_state_label_preview or "<none>"
        return {
            "bucket_label": label,
            "status": "dominant",
            "state_label": state_label,
            "state_label_preview": dominant_state_label_preview,
            "bundle_count": dominant_state_bundle_count,
            "summary": f"{label} already has a unique dominant state {dominant_state_label_preview}",
            "next_action": f"carry {label} forward on its dominant representative state {dominant_state_label_preview}",
        }

    if top_state_tie_count > 1 and top_state_bundle_count > 0:
        state_label = "state" if top_state_tie_count == 1 else "states"
        bundle_label = "bundle" if top_state_bundle_count == 1 else "bundles"
        return {
            "bucket_label": label,
            "status": "tied",
            "state_label": None,
            "state_label_preview": None,
            "bundle_count": top_state_bundle_count,
            "summary": (
                f"{label} is still tied across {top_state_tie_count} top {state_label} "
                f"at {top_state_bundle_count} {bundle_label} each"
            ),
            "next_action": f"wait for one dominant {label} state to emerge before narrowing this seam",
        }

    return {
        "bucket_label": label,
        "status": "unresolved",
        "state_label": None,
        "state_label_preview": None,
        "bundle_count": 0,
        "summary": f"{label} still varies without one surfaced representative state",
        "next_action": f"review {label} branch fanout directly before narrowing this seam",
    }


def summarize_branch_selector_compatibility_target_narrowing_candidate_from_query_two_alignment(
    query_two_alignment: dict[str, Any] | None,
) -> dict[str, Any]:
    states = list((query_two_alignment or {}).get("states") or [])
    if not states:
        return {
            "bucket_label": "query-#2",
            "status": "unavailable",
            "state_label": None,
            "state_label_preview": None,
            "bundle_count": 0,
            "summary": "query-#2 has no surfaced internally aligned bundle states yet",
            "next_action": "refresh surfaced query-#2 aligned states before narrowing this seam",
        }

    top_state_bundle_count = 0
    top_states: list[dict[str, Any]] = []
    for state in states:
        bundle_count = len(state.get("bundle_labels") or [])
        if bundle_count > top_state_bundle_count:
            top_state_bundle_count = bundle_count
            top_states = [state]
        elif bundle_count == top_state_bundle_count:
            top_states.append(state)

    if len(states) == 1:
        state_label = str(states[0].get("state_label") or "<none>")
        state_label_preview = preview_text(state_label, limit=96) or state_label
        return {
            "bucket_label": "query-#2",
            "status": "stable",
            "state_label": state_label,
            "state_label_preview": state_label_preview,
            "bundle_count": len(states[0].get("bundle_labels") or []),
            "summary": f"query-#2 is already stable on {state_label_preview}",
            "next_action": f"carry query-#2 forward on its stable aligned branch {state_label_preview}",
        }

    if len(top_states) == 1 and top_state_bundle_count > 0:
        state_label = str(top_states[0].get("state_label") or "<none>")
        state_label_preview = preview_text(state_label, limit=96) or state_label
        return {
            "bucket_label": "query-#2",
            "status": "dominant",
            "state_label": state_label,
            "state_label_preview": state_label_preview,
            "bundle_count": top_state_bundle_count,
            "summary": f"query-#2 already has a unique dominant aligned branch {state_label_preview}",
            "next_action": f"carry query-#2 forward on its dominant aligned branch {state_label_preview}",
        }

    state_label = "state" if len(top_states) == 1 else "states"
    bundle_label = "bundle" if top_state_bundle_count == 1 else "bundles"
    return {
        "bucket_label": "query-#2",
        "status": "tied",
        "state_label": None,
        "state_label_preview": None,
        "bundle_count": top_state_bundle_count,
        "summary": (
            f"query-#2 is still tied across {len(top_states)} top {state_label} "
            f"at {top_state_bundle_count} {bundle_label} each"
        ),
        "next_action": "resolve the query-#2 branch tie before narrowing this seam",
    }


def summarize_branch_selector_compatibility_target_narrowing_candidate_from_later_query_fanout(
    query_two_alignment: dict[str, Any] | None,
    query_two_later_query_fanout: dict[str, Any] | None,
) -> dict[str, Any]:
    query_two_states = list((query_two_alignment or {}).get("states") or [])
    if not query_two_states:
        return {
            "bucket_label": "later-query drift",
            "status": "unavailable",
            "state_label": None,
            "state_label_preview": None,
            "bundle_count": 0,
            "summary": "later-query drift has no surfaced query-#2 branch context yet",
            "next_action": "refresh query-#2 branch context before narrowing later-query drift",
        }

    top_query_two_bundle_count = 0
    top_query_two_states: list[dict[str, Any]] = []
    for state in query_two_states:
        bundle_count = len(state.get("bundle_labels") or [])
        if bundle_count > top_query_two_bundle_count:
            top_query_two_bundle_count = bundle_count
            top_query_two_states = [state]
        elif bundle_count == top_query_two_bundle_count:
            top_query_two_states.append(state)

    if len(query_two_states) == 1:
        selected_query_two_state = query_two_states[0]
    elif len(top_query_two_states) == 1 and top_query_two_bundle_count > 0:
        selected_query_two_state = top_query_two_states[0]
    else:
        state_label = "state" if len(top_query_two_states) == 1 else "states"
        bundle_label = "bundle" if top_query_two_bundle_count == 1 else "bundles"
        return {
            "bucket_label": "later-query drift",
            "status": "needs_query_two_resolution",
            "state_label": None,
            "state_label_preview": None,
            "bundle_count": top_query_two_bundle_count,
            "summary": (
                "later-query drift still needs one stable/dominant query-#2 branch first; "
                f"query-#2 is tied across {len(top_query_two_states)} top {state_label} "
                f"at {top_query_two_bundle_count} {bundle_label} each"
            ),
            "next_action": "resolve query-#2 first, then narrow later-query drift within the chosen branch",
        }

    selected_query_two_state_id = str(selected_query_two_state.get("state_id") or "missing")
    selected_query_two_state_label = str(selected_query_two_state.get("state_label") or "<none>")
    selected_query_two_state_preview = preview_text(selected_query_two_state_label, limit=96) or selected_query_two_state_label
    context_fields = {
        "context_bucket_key": "query_two",
        "context_bucket_label": "query-#2",
        "context_state_label": selected_query_two_state_label,
        "context_state_label_preview": selected_query_two_state_preview,
    }

    grouped_states = list((query_two_later_query_fanout or {}).get("states") or [])
    matching_state = next(
        (
            state
            for state in grouped_states
            if str(state.get("query_two_state_id") or "missing") == selected_query_two_state_id
        ),
        None,
    )
    if matching_state is None:
        return {
            "bucket_label": "later-query drift",
            "status": "unavailable",
            "state_label": None,
            "state_label_preview": None,
            "bundle_count": 0,
            **context_fields,
            "summary": (
                "later-query drift has no surfaced later-query states yet for the chosen query-#2 branch "
                f"{selected_query_two_state_preview}"
            ),
            "next_action": (
                "refresh later-query states for the chosen query-#2 branch "
                f"{selected_query_two_state_preview} before narrowing this seam"
            ),
        }

    later_query_states = list(matching_state.get("later_query_states") or [])
    if not later_query_states:
        return {
            "bucket_label": "later-query drift",
            "status": "unavailable",
            "state_label": None,
            "state_label_preview": None,
            "bundle_count": 0,
            **context_fields,
            "summary": (
                "later-query drift has no surfaced later-query states yet for the chosen query-#2 branch "
                f"{selected_query_two_state_preview}"
            ),
            "next_action": (
                "refresh later-query states for the chosen query-#2 branch "
                f"{selected_query_two_state_preview} before narrowing this seam"
            ),
        }

    top_later_query_bundle_count = 0
    top_later_query_states: list[dict[str, Any]] = []
    for state in later_query_states:
        bundle_count = len(state.get("bundle_labels") or [])
        if bundle_count > top_later_query_bundle_count:
            top_later_query_bundle_count = bundle_count
            top_later_query_states = [state]
        elif bundle_count == top_later_query_bundle_count:
            top_later_query_states.append(state)

    if len(later_query_states) == 1:
        state_label = str(later_query_states[0].get("state_label") or "<none>")
        state_label_preview = preview_text(state_label, limit=96) or state_label
        return {
            "bucket_label": "later-query drift",
            "status": "stable",
            "state_label": state_label,
            "state_label_preview": state_label_preview,
            "bundle_count": len(later_query_states[0].get("bundle_labels") or []),
            **context_fields,
            "summary": (
                "later-query drift is already stable within query-#2 branch "
                f"{selected_query_two_state_preview} on {state_label_preview}"
            ),
            "next_action": (
                "carry later-query drift forward within query-#2 branch "
                f"{selected_query_two_state_preview} on stable state {state_label_preview}"
            ),
        }

    if len(top_later_query_states) == 1 and top_later_query_bundle_count > 0:
        state_label = str(top_later_query_states[0].get("state_label") or "<none>")
        state_label_preview = preview_text(state_label, limit=96) or state_label
        return {
            "bucket_label": "later-query drift",
            "status": "dominant",
            "state_label": state_label,
            "state_label_preview": state_label_preview,
            "bundle_count": top_later_query_bundle_count,
            **context_fields,
            "summary": (
                "later-query drift already has a unique dominant state within query-#2 branch "
                f"{selected_query_two_state_preview}: {state_label_preview}"
            ),
            "next_action": (
                "carry later-query drift forward within query-#2 branch "
                f"{selected_query_two_state_preview} on dominant state {state_label_preview}"
            ),
        }

    state_label = "state" if len(top_later_query_states) == 1 else "states"
    bundle_label = "bundle" if top_later_query_bundle_count == 1 else "bundles"
    return {
        "bucket_label": "later-query drift",
        "status": "tied",
        "state_label": None,
        "state_label_preview": None,
        "bundle_count": top_later_query_bundle_count,
        **context_fields,
        "summary": (
            "later-query drift is still tied within query-#2 branch "
            f"{selected_query_two_state_preview} across {len(top_later_query_states)} top {state_label} "
            f"at {top_later_query_bundle_count} {bundle_label} each"
        ),
        "next_action": (
            "wait for one dominant later-query state within query-#2 branch "
            f"{selected_query_two_state_preview} before narrowing this seam"
        ),
    }


def normalize_branch_selector_compatibility_target_contract_label(value: Any) -> str:
    if isinstance(value, str):
        return value.strip() or "<none>"
    if value is not None:
        return str(value).strip() or "<none>"
    return "<none>"


def render_branch_selector_compatibility_target_contract_state(
    state_label: Any,
    *,
    context_bucket_label: Any = None,
    context_state_label: Any = None,
) -> str:
    normalized_state_label = normalize_branch_selector_compatibility_target_contract_label(state_label)
    normalized_context_state_label = normalize_branch_selector_compatibility_target_contract_label(
        context_state_label
    )
    if normalized_context_state_label == "<none>":
        return normalized_state_label
    normalized_context_bucket_label = normalize_branch_selector_compatibility_target_contract_label(
        context_bucket_label
    )
    return (
        f"{normalized_state_label} "
        f"(within {normalized_context_bucket_label} {normalized_context_state_label})"
    )


def normalize_branch_selector_compatibility_target_bucket_candidate_details(
    candidates: Iterable[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    normalized_details: list[dict[str, Any]] = []
    seen_bucket_keys: set[str] = set()
    for candidate in candidates or []:
        if not isinstance(candidate, dict):
            continue
        bucket_key = str(candidate.get("bucket_key") or "").strip()
        if not bucket_key or bucket_key in seen_bucket_keys:
            continue
        seen_bucket_keys.add(bucket_key)
        try:
            bundle_count = int(candidate.get("bundle_count") or 0)
        except (TypeError, ValueError):
            bundle_count = 0
        normalized_details.append(
            {
                "bucket_key": bucket_key,
                "bucket_label": str(
                    candidate.get("bucket_label") or compatibility_target_bucket_label(bucket_key)
                ),
                "status": str(candidate.get("status") or candidate.get("candidate_status") or "<none>"),
                "state_label": normalize_branch_selector_compatibility_target_contract_label(
                    candidate.get("state_label") or candidate.get("state_label_preview")
                ),
                "context_bucket_label": normalize_branch_selector_compatibility_target_contract_label(
                    candidate.get("context_bucket_label")
                ),
                "context_state_label": normalize_branch_selector_compatibility_target_contract_label(
                    candidate.get("context_state_label") or candidate.get("context_state_label_preview")
                ),
                "bundle_count": bundle_count,
                "summary": str(candidate.get("summary") or "").strip(),
                "next_action": str(candidate.get("next_action") or "").strip(),
            }
        )

    order_index = {
        bucket_key: index for index, bucket_key in enumerate(COMPATIBILITY_TARGET_BUCKET_ORDER)
    }
    return sorted(
        normalized_details,
        key=lambda detail: (
            order_index.get(str(detail.get("bucket_key") or ""), len(order_index)),
            str(detail.get("bucket_key") or ""),
        ),
    )


def render_branch_selector_compatibility_target_bucket_candidate_review_lines(
    details: Iterable[dict[str, Any]] | None,
    *,
    bucket_keys: Iterable[str] | None = None,
) -> list[str]:
    normalized_details = normalize_branch_selector_compatibility_target_bucket_candidate_details(details)
    detail_by_bucket_key = {
        str(detail.get("bucket_key") or ""): detail for detail in normalized_details
    }
    ordered_bucket_keys = order_compatibility_target_bucket_keys(
        bucket_keys if bucket_keys is not None else detail_by_bucket_key
    )
    rendered_lines: list[str] = []
    for bucket_key in ordered_bucket_keys:
        detail = detail_by_bucket_key.get(bucket_key)
        if not detail:
            continue
        label = str(detail.get("bucket_label") or compatibility_target_bucket_label(bucket_key)).strip()
        status = str(detail.get("status") or "<none>").strip() or "<none>"
        state_label = normalize_branch_selector_compatibility_target_contract_label(
            detail.get("state_label")
        )
        line = f"{bucket_key}={label}"
        if state_label != "<none>":
            line += (
                " -> "
                + render_branch_selector_compatibility_target_contract_state(
                    state_label,
                    context_bucket_label=detail.get("context_bucket_label"),
                    context_state_label=detail.get("context_state_label"),
                )
            )
        line += f" [{status}"
        bundle_count = int(detail.get("bundle_count") or 0)
        if bundle_count > 0:
            bundle_label = "bundle" if bundle_count == 1 else "bundles"
            line += f"; {bundle_count} {bundle_label}"
        line += "]"
        summary = str(detail.get("summary") or "").strip()
        if summary:
            line += f" ({summary})"
        rendered_lines.append(line)
    return rendered_lines


def summarize_branch_selector_compatibility_target_bucket_candidate_next_actions(
    details: Iterable[dict[str, Any]] | None,
    *,
    bucket_keys: Iterable[str] | None = None,
) -> list[str]:
    normalized_details = normalize_branch_selector_compatibility_target_bucket_candidate_details(details)
    detail_by_bucket_key = {
        str(detail.get("bucket_key") or ""): detail for detail in normalized_details
    }
    ordered_bucket_keys = order_compatibility_target_bucket_keys(
        bucket_keys if bucket_keys is not None else detail_by_bucket_key
    )
    rendered_actions: list[str] = []
    for bucket_key in ordered_bucket_keys:
        detail = detail_by_bucket_key.get(bucket_key)
        if not detail:
            continue
        next_action = str(detail.get("next_action") or "").strip()
        if not next_action:
            continue
        label = str(detail.get("bucket_label") or compatibility_target_bucket_label(bucket_key)).strip()
        rendered_actions.append(f"{bucket_key}={label}: {next_action}")
    return rendered_actions


def render_runtime_only_missing_candidate_bucket_review_lines(
    bucket_keys: Iterable[str] | None,
) -> list[str]:
    ordered_bucket_keys = order_compatibility_target_bucket_keys(bucket_keys or [])
    rendered_lines: list[str] = []
    for bucket_key in ordered_bucket_keys:
        label = compatibility_target_bucket_label(bucket_key)
        rendered_lines.append(
            f"{bucket_key}={label} (missing narrowed-candidate coverage in this report)"
        )
    return rendered_lines


def render_runtime_only_inferred_candidate_bucket_review_line(
    bucket_key: str,
    coverage_kind: str,
) -> str | None:
    label = compatibility_target_bucket_label(bucket_key)
    if coverage_kind == "ready":
        return (
            f"{bucket_key}={label} "
            "(carried narrowed-candidate coverage says this runtime-only blocker is already represented in the narrowed target, but the detailed representative review line is unavailable in this report)"
        )
    if coverage_kind == "unresolved":
        return (
            f"{bucket_key}={label} "
            "(carried narrowed-candidate coverage says this runtime-only blocker still needs more narrowed-target review, but the detailed review line is unavailable in this report)"
        )
    return None


def render_runtime_only_missing_candidate_bucket_next_actions(
    bucket_keys: Iterable[str] | None,
) -> list[str]:
    ordered_bucket_keys = order_compatibility_target_bucket_keys(bucket_keys or [])
    return [
        (
            f"{bucket_key}={compatibility_target_bucket_label(bucket_key)}: "
            "refresh narrowed-candidate status on the next family report"
        )
        for bucket_key in ordered_bucket_keys
    ]


def render_runtime_only_unresolved_bucket_next_actions(
    bucket_keys: Iterable[str] | None,
) -> list[str]:
    ordered_bucket_keys = order_compatibility_target_bucket_keys(bucket_keys or [])
    return [
        (
            f"{bucket_key}={compatibility_target_bucket_label(bucket_key)}: "
            f"review the remaining {compatibility_target_bucket_label(bucket_key)} branch fanout before narrowing this seam"
        )
        for bucket_key in ordered_bucket_keys
    ]


def summarize_bucket_key_prefixed_surface_line_map(
    lines: Iterable[str] | None,
) -> dict[str, str]:
    line_map: dict[str, str] = {}
    for raw_line in lines or []:
        line = str(raw_line).strip()
        if not line:
            continue
        bucket_key, separator, _ = line.partition("=")
        bucket_key = bucket_key.strip()
        if not separator or not bucket_key or bucket_key in line_map:
            continue
        line_map[bucket_key] = line
    return line_map


def summarize_bucket_keys_from_prefixed_surface_lines(
    lines: Iterable[str] | None,
) -> list[str]:
    return order_compatibility_target_bucket_keys(
        summarize_bucket_key_prefixed_surface_line_map(lines).keys()
    )


def summarize_runtime_only_candidate_review_line_records(
    lines: Iterable[str] | None,
) -> dict[str, dict[str, Any]]:
    records: dict[str, dict[str, Any]] = {}
    for bucket_key, line in summarize_bucket_key_prefixed_surface_line_map(lines).items():
        candidate_status_match = re.search(r"\[([a-z_]+);", line)
        candidate_status = candidate_status_match.group(1) if candidate_status_match else None
        if "missing narrowed-candidate coverage in this report" in line:
            coverage_kind = "missing"
        elif candidate_status in COMPATIBILITY_TARGET_READY_CANDIDATE_STATUSES:
            coverage_kind = "ready"
        elif candidate_status is not None:
            coverage_kind = "unresolved"
        else:
            coverage_kind = "covered"
        records[bucket_key] = {
            "bucket_key": bucket_key,
            "line": line,
            "candidate_status": candidate_status,
            "coverage_kind": coverage_kind,
        }
    return records


def resolve_runtime_only_candidate_record_coverage_kind(
    bucket_key: str,
    record: dict[str, Any] | None,
    *,
    ready_bucket_keys: Iterable[str] | None = None,
    unresolved_bucket_keys: Iterable[str] | None = None,
) -> str:
    coverage_kind = str((record or {}).get("coverage_kind") or "").strip()
    if coverage_kind != "covered":
        return coverage_kind
    ready_bucket_key_set = {str(item) for item in (ready_bucket_keys or []) if item is not None}
    if bucket_key in ready_bucket_key_set:
        return "ready"
    unresolved_bucket_key_set = {
        str(item) for item in (unresolved_bucket_keys or []) if item is not None
    }
    if bucket_key in unresolved_bucket_key_set:
        return "unresolved"
    return "unresolved"


def render_runtime_only_blocking_bucket_coverage_lines(
    bucket_keys: Iterable[str] | None,
    bucket_candidate_details: Iterable[dict[str, Any]] | None,
) -> list[str]:
    ordered_bucket_keys = order_compatibility_target_bucket_keys(bucket_keys or [])
    normalized_candidate_details = normalize_branch_selector_compatibility_target_bucket_candidate_details(
        bucket_candidate_details
    )
    candidate_detail_by_key = {
        str(detail.get("bucket_key") or ""): detail for detail in normalized_candidate_details
    }
    rendered_lines: list[str] = []
    for bucket_key in ordered_bucket_keys:
        if bucket_key in candidate_detail_by_key:
            rendered_lines.extend(
                render_branch_selector_compatibility_target_bucket_candidate_review_lines(
                    normalized_candidate_details,
                    bucket_keys=[bucket_key],
                )
            )
            continue
        rendered_lines.extend(
            render_runtime_only_missing_candidate_bucket_review_lines([bucket_key])
        )
    return rendered_lines


def resolve_freeze_vs_runtime_decision_render_fields(
    freeze_vs_runtime_decision: dict[str, Any] | None,
) -> dict[str, Any]:
    decision = dict(freeze_vs_runtime_decision or {})

    changed_bucket_details = [
        detail
        for detail in (decision.get("changed_bucket_details") or [])
        if isinstance(detail, dict)
    ]
    blocking_bucket_review_lines = [
        str(line)
        for line in (decision.get("blocking_bucket_review_lines") or [])
        if str(line).strip()
    ]
    line_backed_blocking_bucket_keys = summarize_bucket_keys_from_prefixed_surface_lines(
        blocking_bucket_review_lines
    )
    stored_exact_changed_bucket_lines = [
        str(line)
        for line in (decision.get("exact_changed_bucket_lines") or [])
        if str(line).strip()
    ]

    blocking_bucket_keys = (
        line_backed_blocking_bucket_keys
        if line_backed_blocking_bucket_keys
        else order_compatibility_target_bucket_keys(
            [
                str(bucket_key)
                for bucket_key in (decision.get("blocking_bucket_keys") or [])
                if bucket_key is not None
            ]
        )
    )
    changed_bucket_keys = resolve_branch_selector_compatibility_target_contract_changed_bucket_keys(
        stored_keys=decision.get("changed_bucket_keys"),
        stored_lines=stored_exact_changed_bucket_lines,
        changed_bucket_details=changed_bucket_details,
    )
    changed_bucket_detail_coverage_complete = (
        summarize_branch_selector_compatibility_target_contract_changed_bucket_detail_coverage_complete(
            changed_bucket_keys,
            changed_bucket_details,
        )
    )
    if changed_bucket_details:
        changed_bucket_transition_summary_map = (
            resolve_branch_selector_compatibility_target_contract_changed_bucket_transition_summary_map(
                stored_summary_map=decision.get("changed_bucket_transition_summary_map"),
                changed_bucket_details=changed_bucket_details,
                bucket_keys=changed_bucket_keys,
            )
        )
        changed_bucket_transition_summaries = (
            resolve_branch_selector_compatibility_target_contract_changed_bucket_transition_summaries(
                stored_summaries=decision.get("changed_bucket_transition_summaries"),
                changed_bucket_details=changed_bucket_details,
                changed_bucket_transition_summary_map=changed_bucket_transition_summary_map,
                bucket_keys=changed_bucket_keys,
            )
        )
        exact_changed_bucket_lines = resolve_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
            stored_lines=stored_exact_changed_bucket_lines,
            changed_bucket_transition_summary_map=changed_bucket_transition_summary_map,
            bucket_keys=changed_bucket_keys,
        )
        focus_changed_bucket_transition_lines = (
            resolve_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
                stored_lines=decision.get("focus_changed_bucket_transition_lines"),
                changed_bucket_transition_summary_map=changed_bucket_transition_summary_map,
                bucket_keys=COMPATIBILITY_TARGET_CONTINUITY_FOCUS_BUCKET_KEYS,
            )
        )
        changed_field_counts = resolve_branch_selector_compatibility_target_contract_changed_field_counts(
            stored_counts=decision.get("changed_field_counts"),
            changed_bucket_details=changed_bucket_details,
        )
        changed_field_profile = resolve_branch_selector_compatibility_target_contract_changed_field_profile(
            stored_profile=decision.get("changed_field_profile"),
            changed_field_counts=changed_field_counts,
        )
        metadata_only_changed_bucket_keys = resolve_branch_selector_compatibility_target_contract_metadata_only_changed_bucket_keys(
            stored_keys=decision.get("metadata_only_changed_bucket_keys"),
            changed_bucket_details=changed_bucket_details,
            prefer_stored_backfill=not changed_bucket_detail_coverage_complete,
        )
        representative_state_changed_bucket_keys = resolve_branch_selector_compatibility_target_contract_representative_state_changed_bucket_keys(
            stored_keys=decision.get("representative_state_changed_bucket_keys"),
            changed_bucket_details=changed_bucket_details,
            prefer_stored_backfill=not changed_bucket_detail_coverage_complete,
        )
    else:
        changed_bucket_transition_summaries = [
            str(summary)
            for summary in (decision.get("changed_bucket_transition_summaries") or [])
            if str(summary).strip()
        ]
        changed_bucket_transition_summary_map = {
            str(bucket_key).strip(): str(summary).strip()
            for bucket_key, summary in (
                decision.get("changed_bucket_transition_summary_map") or {}
            ).items()
            if str(bucket_key).strip() and str(summary).strip()
        }
        exact_changed_bucket_lines = stored_exact_changed_bucket_lines
        focus_changed_bucket_transition_lines = [
            str(line)
            for line in (decision.get("focus_changed_bucket_transition_lines") or [])
            if str(line).strip()
        ]
        changed_field_counts = {
            str(field_name).strip(): int(count)
            for field_name, count in (decision.get("changed_field_counts") or {}).items()
            if str(field_name).strip() and str(count).strip().lstrip("-").isdigit() and int(count) > 0
        }
        changed_field_profile = str(decision.get("changed_field_profile") or "<none>")
        metadata_only_changed_bucket_keys = order_compatibility_target_bucket_keys(
            [
                str(bucket_key)
                for bucket_key in (decision.get("metadata_only_changed_bucket_keys") or [])
                if bucket_key is not None
            ]
        )
        representative_state_changed_bucket_keys = order_compatibility_target_bucket_keys(
            [
                str(bucket_key)
                for bucket_key in (
                    decision.get("representative_state_changed_bucket_keys") or []
                )
                if bucket_key is not None
            ]
        )
    if changed_bucket_details:
        change_classification_detail_complete = (
            summarize_branch_selector_compatibility_target_contract_change_classification_detail_complete(
                changed_bucket_details
            )
        )
        change_classification_source = (
            resolve_branch_selector_compatibility_target_contract_change_classification_source(
                changed_bucket_details=changed_bucket_details,
                stored_metadata_only_changed_bucket_keys=decision.get(
                    "metadata_only_changed_bucket_keys"
                ),
                stored_representative_state_changed_bucket_keys=decision.get(
                    "representative_state_changed_bucket_keys"
                ),
            )
        )
    else:
        change_classification_detail_complete = bool(
            decision.get("change_classification_detail_complete")
        )
        change_classification_source = str(
            decision.get("change_classification_source") or "<none>"
        )
    if changed_bucket_details:
        change_review_summary = resolve_branch_selector_compatibility_target_contract_change_review_summary(
            stored_summary=decision.get("change_review_summary"),
            changed_field_profile=changed_field_profile,
            changed_field_counts=changed_field_counts,
            changed_bucket_transition_summaries=changed_bucket_transition_summaries,
        )
        focus_change_review_summary = (
            resolve_branch_selector_compatibility_target_contract_focus_change_review_summary(
                stored_summary=decision.get("focus_change_review_summary"),
                changed_field_profile=changed_field_profile,
                changed_field_counts=changed_field_counts,
                focus_changed_bucket_transition_lines=focus_changed_bucket_transition_lines,
                exact_changed_bucket_lines=exact_changed_bucket_lines,
            )
        )
    else:
        change_review_summary = str(decision.get("change_review_summary") or "<none>")
        focus_change_review_summary = str(
            decision.get("focus_change_review_summary") or "<none>"
        )
    if change_classification_source == "details":
        contract_change_signal = summarize_branch_selector_compatibility_target_contract_change_signal(
            status=str(decision.get("continuity_status") or "<none>"),
            changed_bucket_keys=changed_bucket_keys,
            metadata_only_changed_bucket_keys=metadata_only_changed_bucket_keys,
            representative_state_changed_bucket_keys=representative_state_changed_bucket_keys,
        )
    else:
        contract_change_signal = str(decision.get("contract_change_signal") or "<none>")
    stored_runtime_blocking_changed_bucket_keys = order_compatibility_target_bucket_keys(
        [
            str(bucket_key)
            for bucket_key in (decision.get("runtime_blocking_changed_bucket_keys") or [])
            if bucket_key is not None
        ]
    )
    stored_freeze_only_changed_bucket_keys = order_compatibility_target_bucket_keys(
        [
            str(bucket_key)
            for bucket_key in (decision.get("freeze_only_changed_bucket_keys") or [])
            if bucket_key is not None
        ]
    )
    stored_runtime_only_blocking_bucket_keys = order_compatibility_target_bucket_keys(
        [
            str(bucket_key)
            for bucket_key in (decision.get("runtime_only_blocking_bucket_keys") or [])
            if bucket_key is not None
        ]
    )

    if blocking_bucket_keys or changed_bucket_keys:
        runtime_blocking_changed_bucket_keys = summarize_compatibility_target_bucket_key_overlap(
            changed_bucket_keys,
            blocking_bucket_keys,
        )
        freeze_only_changed_bucket_keys = summarize_compatibility_target_bucket_key_difference(
            changed_bucket_keys,
            runtime_blocking_changed_bucket_keys,
        )
        runtime_only_blocking_bucket_keys = summarize_compatibility_target_bucket_key_difference(
            blocking_bucket_keys,
            runtime_blocking_changed_bucket_keys,
        )
    else:
        runtime_blocking_changed_bucket_keys = stored_runtime_blocking_changed_bucket_keys
        freeze_only_changed_bucket_keys = stored_freeze_only_changed_bucket_keys
        runtime_only_blocking_bucket_keys = stored_runtime_only_blocking_bucket_keys

    blocking_bucket_line_map = summarize_bucket_key_prefixed_surface_line_map(
        blocking_bucket_review_lines
    )
    exact_changed_bucket_line_map = summarize_bucket_key_prefixed_surface_line_map(
        exact_changed_bucket_lines
    )
    def resolve_bucket_review_lines(
        bucket_keys: list[str],
        primary_line_maps: list[dict[str, str]],
        stored_lines: list[str],
    ) -> list[str]:
        if not bucket_keys:
            return []
        stored_line_map = summarize_bucket_key_prefixed_surface_line_map(stored_lines)
        if any(primary_line_maps):
            resolved_lines: list[str] = []
            for bucket_key in bucket_keys:
                line = next(
                    (
                        line_map[bucket_key]
                        for line_map in primary_line_maps
                        if bucket_key in line_map
                    ),
                    None,
                )
                stored_line = stored_line_map.get(bucket_key)
                if (
                    line is not None
                    and stored_line is not None
                    and summarize_branch_selector_compatibility_target_contract_exact_changed_bucket_line_is_generic(
                        bucket_key,
                        line,
                    )
                ):
                    line = stored_line
                elif line is None and stored_line is not None:
                    line = stored_line
                if line is not None:
                    resolved_lines.append(line)
            return resolved_lines
        if stored_line_map:
            return [
                stored_line_map[bucket_key]
                for bucket_key in bucket_keys
                if bucket_key in stored_line_map
            ]
        return stored_lines

    stored_runtime_blocking_changed_bucket_review_lines = [
        str(line)
        for line in (decision.get("runtime_blocking_changed_bucket_review_lines") or [])
        if str(line).strip()
    ]
    runtime_blocking_changed_bucket_review_lines = resolve_bucket_review_lines(
        runtime_blocking_changed_bucket_keys,
        [blocking_bucket_line_map, exact_changed_bucket_line_map],
        stored_runtime_blocking_changed_bucket_review_lines,
    )
    line_backed_runtime_only_blocking_bucket_review_lines = [
        blocking_bucket_line_map[bucket_key]
        for bucket_key in runtime_only_blocking_bucket_keys
        if bucket_key in blocking_bucket_line_map
    ]
    stored_runtime_only_blocking_bucket_review_lines = [
        str(line)
        for line in (decision.get("runtime_only_blocking_bucket_review_lines") or [])
        if str(line).strip()
    ]
    runtime_only_blocking_bucket_review_lines = resolve_bucket_review_lines(
        runtime_only_blocking_bucket_keys,
        [blocking_bucket_line_map],
        stored_runtime_only_blocking_bucket_review_lines,
    )

    ready_review_lines = [
        str(line)
        for line in (decision.get("runtime_only_blocking_ready_bucket_review_lines") or [])
        if str(line).strip()
    ]
    unresolved_review_lines = [
        str(line)
        for line in (decision.get("runtime_only_blocking_unresolved_bucket_review_lines") or [])
        if str(line).strip()
    ]
    missing_review_lines = [
        str(line)
        for line in (decision.get("runtime_only_blocking_missing_candidate_bucket_review_lines") or [])
        if str(line).strip()
    ]
    coverage_lines = [
        str(line)
        for line in (decision.get("runtime_only_blocking_bucket_coverage_lines") or [])
        if str(line).strip()
    ]
    ready_line_records = summarize_runtime_only_candidate_review_line_records(ready_review_lines)
    unresolved_line_records = summarize_runtime_only_candidate_review_line_records(
        unresolved_review_lines
    )
    missing_line_records = summarize_runtime_only_candidate_review_line_records(
        missing_review_lines
    )
    coverage_line_records = summarize_runtime_only_candidate_review_line_records(coverage_lines)
    candidate_line_records = {
        **missing_line_records,
        **unresolved_line_records,
        **ready_line_records,
    }
    for bucket_key, record in coverage_line_records.items():
        if record.get("coverage_kind") != "covered" or bucket_key not in candidate_line_records:
            candidate_line_records[bucket_key] = record

    stored_ready_bucket_keys = order_compatibility_target_bucket_keys(
        [
            str(bucket_key)
            for bucket_key in (decision.get("runtime_only_blocking_ready_bucket_keys") or [])
            if bucket_key is not None
        ]
    )
    stored_bucket_candidate_details = (
        normalize_branch_selector_compatibility_target_bucket_candidate_details(
            decision.get("bucket_candidates") or []
        )
    )
    stored_bucket_candidate_detail_by_key = {
        str(detail.get("bucket_key") or ""): detail
        for detail in stored_bucket_candidate_details
    }
    detail_backed_candidate_bucket_keys = (
        summarize_compatibility_target_bucket_key_overlap(
            runtime_only_blocking_bucket_keys,
            stored_bucket_candidate_detail_by_key,
        )
    )
    detail_ready_bucket_keys = [
        bucket_key
        for bucket_key in detail_backed_candidate_bucket_keys
        if str(
            (stored_bucket_candidate_detail_by_key.get(bucket_key) or {}).get("status")
            or "<none>"
        )
        in COMPATIBILITY_TARGET_READY_CANDIDATE_STATUSES
    ]
    detail_unresolved_bucket_keys = summarize_compatibility_target_bucket_key_difference(
        detail_backed_candidate_bucket_keys,
        detail_ready_bucket_keys,
    )
    stored_unresolved_bucket_keys = order_compatibility_target_bucket_keys(
        [
            str(bucket_key)
            for bucket_key in (
                decision.get("runtime_only_blocking_unresolved_bucket_keys") or []
            )
            if bucket_key is not None
        ]
    )
    stored_missing_candidate_bucket_keys = order_compatibility_target_bucket_keys(
        [
            str(bucket_key)
            for bucket_key in (
                decision.get("runtime_only_blocking_missing_candidate_bucket_keys") or []
            )
            if bucket_key is not None
        ]
    )
    stored_candidate_bucket_keys = order_compatibility_target_bucket_keys(
        list(
            dict.fromkeys(
                stored_ready_bucket_keys
                + stored_unresolved_bucket_keys
                + stored_missing_candidate_bucket_keys
            )
        )
    )
    merged_stored_ready_bucket_keys = order_compatibility_target_bucket_keys(
        list(dict.fromkeys(detail_ready_bucket_keys + stored_ready_bucket_keys))
    )
    merged_stored_unresolved_bucket_keys = order_compatibility_target_bucket_keys(
        list(dict.fromkeys(detail_unresolved_bucket_keys + stored_unresolved_bucket_keys))
    )
    ready_bucket_keys_from_lines = [
        bucket_key
        for bucket_key, record in candidate_line_records.items()
        if resolve_runtime_only_candidate_record_coverage_kind(
            bucket_key,
            record,
            ready_bucket_keys=merged_stored_ready_bucket_keys,
            unresolved_bucket_keys=merged_stored_unresolved_bucket_keys,
        )
        == "ready"
    ]
    unresolved_bucket_keys_from_lines = [
        bucket_key
        for bucket_key, record in candidate_line_records.items()
        if resolve_runtime_only_candidate_record_coverage_kind(
            bucket_key,
            record,
            ready_bucket_keys=merged_stored_ready_bucket_keys,
            unresolved_bucket_keys=merged_stored_unresolved_bucket_keys,
        )
        == "unresolved"
    ]
    missing_bucket_keys_from_lines = [
        bucket_key
        for bucket_key, record in candidate_line_records.items()
        if resolve_runtime_only_candidate_record_coverage_kind(
            bucket_key,
            record,
            ready_bucket_keys=merged_stored_ready_bucket_keys,
            unresolved_bucket_keys=merged_stored_unresolved_bucket_keys,
        )
        == "missing"
    ]
    line_backed_candidate_bucket_keys = order_compatibility_target_bucket_keys(
        [
            str(bucket_key)
            for bucket_key in candidate_line_records
            if bucket_key is not None
        ]
    )
    combined_candidate_bucket_keys = order_compatibility_target_bucket_keys(
        list(
            dict.fromkeys(
                line_backed_candidate_bucket_keys
                + detail_backed_candidate_bucket_keys
                + stored_candidate_bucket_keys
            )
        )
    )
    line_backed_runtime_only_blocking_bucket_keys = (
        summarize_bucket_keys_from_prefixed_surface_lines(
            line_backed_runtime_only_blocking_bucket_review_lines
        )
    )
    line_backed_runtime_only_blocker_partition_complete = bool(
        runtime_only_blocking_bucket_keys
        and summarize_compatibility_target_bucket_key_overlap(
            runtime_only_blocking_bucket_keys,
            line_backed_runtime_only_blocking_bucket_keys,
        )
        == runtime_only_blocking_bucket_keys
    )
    candidate_partition_complete = bool(
        runtime_only_blocking_bucket_keys
        and summarize_compatibility_target_bucket_key_overlap(
            runtime_only_blocking_bucket_keys,
            combined_candidate_bucket_keys,
        )
        == runtime_only_blocking_bucket_keys
    )
    supplemental_ready_bucket_keys: list[str] = []
    supplemental_unresolved_bucket_keys: list[str] = []

    if candidate_line_records and (
        candidate_partition_complete
        or line_backed_runtime_only_blocker_partition_complete
    ):
        ready_bucket_keys = order_compatibility_target_bucket_keys(
            [
                str(bucket_key)
                for bucket_key in ready_bucket_keys_from_lines
                if bucket_key is not None
            ]
        )
        unresolved_bucket_keys = order_compatibility_target_bucket_keys(
            [
                str(bucket_key)
                for bucket_key in unresolved_bucket_keys_from_lines
                if bucket_key is not None
            ]
        )
        if candidate_partition_complete:
            key_array_only_candidate_bucket_keys = (
                summarize_compatibility_target_bucket_key_difference(
                    runtime_only_blocking_bucket_keys,
                    line_backed_candidate_bucket_keys,
                )
            )
            supplemental_ready_bucket_keys = (
                summarize_compatibility_target_bucket_key_overlap(
                    key_array_only_candidate_bucket_keys,
                    merged_stored_ready_bucket_keys,
                )
            )
            supplemental_unresolved_bucket_keys = (
                summarize_compatibility_target_bucket_key_overlap(
                    key_array_only_candidate_bucket_keys,
                    merged_stored_unresolved_bucket_keys,
                )
            )
            ready_bucket_keys = order_compatibility_target_bucket_keys(
                list(dict.fromkeys(ready_bucket_keys + supplemental_ready_bucket_keys))
            )
            unresolved_bucket_keys = order_compatibility_target_bucket_keys(
                list(
                    dict.fromkeys(
                        unresolved_bucket_keys + supplemental_unresolved_bucket_keys
                    )
                )
            )
    elif candidate_partition_complete:
        ready_bucket_keys = merged_stored_ready_bucket_keys
        unresolved_bucket_keys = merged_stored_unresolved_bucket_keys
    else:
        ready_bucket_keys = []
        unresolved_bucket_keys = []
        stored_missing_candidate_bucket_keys = []

    candidate_evidence_present = bool(
        candidate_partition_complete
        or (
            candidate_line_records and line_backed_runtime_only_blocker_partition_complete
        )
    )
    if runtime_only_blocking_bucket_keys and candidate_evidence_present:
        ready_bucket_keys = summarize_compatibility_target_bucket_key_overlap(
            runtime_only_blocking_bucket_keys,
            ready_bucket_keys,
        )
        unresolved_bucket_keys = summarize_compatibility_target_bucket_key_difference(
            summarize_compatibility_target_bucket_key_overlap(
                runtime_only_blocking_bucket_keys,
                unresolved_bucket_keys,
            ),
            ready_bucket_keys,
        )
        covered_bucket_keys = list(dict.fromkeys(ready_bucket_keys + unresolved_bucket_keys))
        missing_candidate_bucket_keys = summarize_compatibility_target_bucket_key_difference(
            runtime_only_blocking_bucket_keys,
            covered_bucket_keys,
        )
    elif runtime_only_blocking_bucket_keys:
        ready_bucket_keys = []
        unresolved_bucket_keys = []
        missing_candidate_bucket_keys = []
    else:
        ready_bucket_keys = []
        unresolved_bucket_keys = []
        missing_candidate_bucket_keys = []

    ready_review_line_map = summarize_bucket_key_prefixed_surface_line_map(ready_review_lines)
    unresolved_review_line_map = summarize_bucket_key_prefixed_surface_line_map(
        unresolved_review_lines
    )
    detail_ready_review_line_map = summarize_bucket_key_prefixed_surface_line_map(
        render_branch_selector_compatibility_target_bucket_candidate_review_lines(
            stored_bucket_candidate_details,
            bucket_keys=detail_ready_bucket_keys,
        )
    )
    detail_unresolved_review_line_map = summarize_bucket_key_prefixed_surface_line_map(
        render_branch_selector_compatibility_target_bucket_candidate_review_lines(
            stored_bucket_candidate_details,
            bucket_keys=detail_unresolved_bucket_keys,
        )
    )
    statusless_key_only_conflicting_runtime_only_candidate_bucket_keys = (
        order_compatibility_target_bucket_keys(
            [
                bucket_key
                for bucket_key, record in coverage_line_records.items()
                if str((record or {}).get("coverage_kind") or "").strip() == "covered"
                and bucket_key in stored_ready_bucket_keys
                and bucket_key in stored_unresolved_bucket_keys
                and bucket_key not in ready_review_line_map
                and bucket_key not in unresolved_review_line_map
                and bucket_key not in detail_ready_review_line_map
                and bucket_key not in detail_unresolved_review_line_map
            ]
        )
    )
    if statusless_key_only_conflicting_runtime_only_candidate_bucket_keys:
        candidate_evidence_present = False
        ready_bucket_keys = []
        unresolved_bucket_keys = []
        missing_candidate_bucket_keys = []

    def filter_bucket_surface_lines(
        bucket_keys: list[str],
        line_map: dict[str, str],
        stored_lines: list[str],
    ) -> list[str]:
        if not bucket_keys:
            return []
        if line_map:
            return [line_map[bucket_key] for bucket_key in bucket_keys if bucket_key in line_map]
        return stored_lines

    def blend_bucket_surface_lines(
        bucket_keys: list[str],
        line_maps: list[dict[str, str]],
        stored_lines: list[str],
    ) -> list[str]:
        if not bucket_keys:
            return []
        stored_line_map = summarize_bucket_key_prefixed_surface_line_map(stored_lines)
        resolved_lines: list[str] = []
        for bucket_key in bucket_keys:
            line = next(
                (
                    line_map[bucket_key]
                    for line_map in line_maps
                    if bucket_key in line_map
                ),
                None,
            )
            if line is None:
                line = stored_line_map.get(bucket_key)
            if line is not None:
                resolved_lines.append(line)
        if resolved_lines:
            return resolved_lines
        if stored_line_map:
            return [
                stored_line_map[bucket_key]
                for bucket_key in bucket_keys
                if bucket_key in stored_line_map
            ]
        return stored_lines

    def resolve_runtime_only_candidate_review_line(
        bucket_key: str,
        record: dict[str, Any] | None,
        *,
        ready_line_map: dict[str, str],
        unresolved_line_map: dict[str, str],
        detail_ready_line_map: dict[str, str],
        detail_unresolved_line_map: dict[str, str],
    ) -> str | None:
        if not record:
            return None
        resolved_coverage_kind = resolve_runtime_only_candidate_record_coverage_kind(
            bucket_key,
            record,
            ready_bucket_keys=merged_stored_ready_bucket_keys,
            unresolved_bucket_keys=merged_stored_unresolved_bucket_keys,
        )
        if str((record or {}).get("coverage_kind") or "").strip() == "covered":
            preferred_line = None
            if resolved_coverage_kind == "ready":
                preferred_line = detail_ready_line_map.get(bucket_key) or ready_line_map.get(
                    bucket_key
                )
            elif resolved_coverage_kind == "unresolved":
                preferred_line = detail_unresolved_line_map.get(
                    bucket_key
                ) or unresolved_line_map.get(bucket_key)
            if preferred_line:
                return preferred_line
            inferred_line = render_runtime_only_inferred_candidate_bucket_review_line(
                bucket_key,
                resolved_coverage_kind,
            )
            if inferred_line:
                return inferred_line
        line = str((record or {}).get("line") or "").strip()
        return line or None

    if candidate_line_records:
        runtime_only_blocking_ready_bucket_review_lines = [
            resolve_runtime_only_candidate_review_line(
                bucket_key,
                candidate_line_records[bucket_key],
                ready_line_map=ready_review_line_map,
                unresolved_line_map=unresolved_review_line_map,
                detail_ready_line_map=detail_ready_review_line_map,
                detail_unresolved_line_map=detail_unresolved_review_line_map,
            )
            for bucket_key in ready_bucket_keys
            if bucket_key in candidate_line_records
        ]
        runtime_only_blocking_unresolved_bucket_review_lines = [
            resolve_runtime_only_candidate_review_line(
                bucket_key,
                candidate_line_records[bucket_key],
                ready_line_map=ready_review_line_map,
                unresolved_line_map=unresolved_review_line_map,
                detail_ready_line_map=detail_ready_review_line_map,
                detail_unresolved_line_map=detail_unresolved_review_line_map,
            )
            for bucket_key in unresolved_bucket_keys
            if bucket_key in candidate_line_records
        ]
        runtime_only_blocking_ready_bucket_review_lines = [
            str(line)
            for line in runtime_only_blocking_ready_bucket_review_lines
            if str(line).strip()
        ]
        runtime_only_blocking_unresolved_bucket_review_lines = [
            str(line)
            for line in runtime_only_blocking_unresolved_bucket_review_lines
            if str(line).strip()
        ]
        runtime_only_blocking_ready_bucket_review_lines.extend(
            [
                detail_ready_review_line_map.get(bucket_key)
                or ready_review_line_map[bucket_key]
                for bucket_key in supplemental_ready_bucket_keys
                if bucket_key in detail_ready_review_line_map
                or bucket_key in ready_review_line_map
            ]
        )
        runtime_only_blocking_unresolved_bucket_review_lines.extend(
            [
                detail_unresolved_review_line_map.get(bucket_key)
                or unresolved_review_line_map[bucket_key]
                for bucket_key in supplemental_unresolved_bucket_keys
                if bucket_key in detail_unresolved_review_line_map
                or bucket_key in unresolved_review_line_map
            ]
        )
    else:
        runtime_only_blocking_ready_bucket_review_lines = blend_bucket_surface_lines(
            ready_bucket_keys,
            [detail_ready_review_line_map, ready_review_line_map],
            ready_review_lines,
        )
        runtime_only_blocking_unresolved_bucket_review_lines = blend_bucket_surface_lines(
            unresolved_bucket_keys,
            [detail_unresolved_review_line_map, unresolved_review_line_map],
            unresolved_review_lines,
        )
    runtime_only_blocking_missing_candidate_bucket_review_lines = [
        candidate_line_records[bucket_key]["line"]
        for bucket_key in missing_candidate_bucket_keys
        if candidate_line_records.get(bucket_key, {}).get("coverage_kind") == "missing"
    ]
    if not runtime_only_blocking_missing_candidate_bucket_review_lines and missing_candidate_bucket_keys:
        runtime_only_blocking_missing_candidate_bucket_review_lines = (
            render_runtime_only_missing_candidate_bucket_review_lines(
                missing_candidate_bucket_keys
            )
        )
    runtime_only_blocking_bucket_coverage_lines: list[str] = []
    if candidate_evidence_present:
        resolved_coverage_line_map = summarize_bucket_key_prefixed_surface_line_map(
            runtime_only_blocking_ready_bucket_review_lines
            + runtime_only_blocking_unresolved_bucket_review_lines
            + runtime_only_blocking_missing_candidate_bucket_review_lines
        )
        for bucket_key in runtime_only_blocking_bucket_keys:
            record = candidate_line_records.get(bucket_key)
            if record:
                resolved_line = resolve_runtime_only_candidate_review_line(
                    bucket_key,
                    record,
                    ready_line_map=ready_review_line_map,
                    unresolved_line_map=unresolved_review_line_map,
                    detail_ready_line_map=detail_ready_review_line_map,
                    detail_unresolved_line_map=detail_unresolved_review_line_map,
                )
                if resolved_line:
                    runtime_only_blocking_bucket_coverage_lines.append(resolved_line)
                continue
            resolved_line = resolved_coverage_line_map.get(bucket_key)
            if resolved_line:
                runtime_only_blocking_bucket_coverage_lines.append(resolved_line)
                continue
            if bucket_key in missing_candidate_bucket_keys:
                runtime_only_blocking_bucket_coverage_lines.extend(
                    render_runtime_only_missing_candidate_bucket_review_lines([bucket_key])
                )

    runtime_only_blocking_missing_candidate_bucket_next_actions = (
        render_runtime_only_missing_candidate_bucket_next_actions(
            missing_candidate_bucket_keys if candidate_evidence_present else []
        )
    )
    stored_runtime_only_blocking_unresolved_bucket_next_actions = [
        str(line)
        for line in (decision.get("runtime_only_blocking_unresolved_bucket_next_actions") or [])
        if str(line).strip()
    ]
    stored_runtime_only_blocking_ready_bucket_next_actions = [
        str(line)
        for line in (decision.get("runtime_only_blocking_ready_bucket_next_actions") or [])
        if str(line).strip()
    ]
    unresolved_next_action_line_map = summarize_bucket_key_prefixed_surface_line_map(
        stored_runtime_only_blocking_unresolved_bucket_next_actions
    )
    ready_next_action_line_map = summarize_bucket_key_prefixed_surface_line_map(
        stored_runtime_only_blocking_ready_bucket_next_actions
    )
    detail_unresolved_next_action_line_map = summarize_bucket_key_prefixed_surface_line_map(
        summarize_branch_selector_compatibility_target_bucket_candidate_next_actions(
            stored_bucket_candidate_details,
            bucket_keys=detail_unresolved_bucket_keys,
        )
    )
    detail_ready_next_action_line_map = summarize_bucket_key_prefixed_surface_line_map(
        summarize_branch_selector_compatibility_target_bucket_candidate_next_actions(
            stored_bucket_candidate_details,
            bucket_keys=detail_ready_bucket_keys,
        )
    )
    runtime_only_blocking_unresolved_bucket_next_actions = blend_bucket_surface_lines(
        unresolved_bucket_keys,
        [detail_unresolved_next_action_line_map, unresolved_next_action_line_map],
        stored_runtime_only_blocking_unresolved_bucket_next_actions,
    )
    unresolved_bucket_keys_missing_next_actions = (
        summarize_compatibility_target_bucket_key_difference(
            unresolved_bucket_keys,
            summarize_bucket_keys_from_prefixed_surface_lines(
                runtime_only_blocking_unresolved_bucket_next_actions
            ),
        )
    )
    if unresolved_bucket_keys_missing_next_actions:
        runtime_only_blocking_unresolved_bucket_next_actions.extend(
            render_runtime_only_unresolved_bucket_next_actions(
                unresolved_bucket_keys_missing_next_actions
            )
        )
    runtime_only_blocking_ready_bucket_next_actions = blend_bucket_surface_lines(
        ready_bucket_keys,
        [detail_ready_next_action_line_map, ready_next_action_line_map],
        stored_runtime_only_blocking_ready_bucket_next_actions,
    )

    runtime_only_blocking_bucket_count = len(runtime_only_blocking_bucket_keys)
    runtime_only_blocking_ready_bucket_count = len(ready_bucket_keys)
    runtime_only_blocking_unresolved_bucket_count = len(unresolved_bucket_keys)
    runtime_only_blocking_missing_candidate_bucket_count = len(
        missing_candidate_bucket_keys
    )

    if not runtime_only_blocking_bucket_keys:
        runtime_only_blocking_candidate_coverage_status = "no_runtime_only_blockers"
        runtime_only_blocking_candidate_coverage_summary = (
            "no runtime-only seam blockers sit outside the carried drift"
        )
    elif not candidate_evidence_present:
        runtime_only_blocking_candidate_coverage_status = "candidate_status_unavailable"
        if statusless_key_only_conflicting_runtime_only_candidate_bucket_keys:
            runtime_only_blocking_candidate_coverage_summary = (
                "runtime-only seam blockers exist, but at least one statusless carried coverage line still conflicts between ready and unresolved narrowed-candidate carry"
            )
        else:
            runtime_only_blocking_candidate_coverage_summary = (
                "runtime-only seam blockers exist, but this report does not carry narrowed-candidate status for them yet"
            )
    elif runtime_only_blocking_missing_candidate_bucket_count == 0:
        runtime_only_blocking_candidate_coverage_status = "complete"
        runtime_only_blocking_candidate_coverage_summary = (
            "every runtime-only seam blocker outside the carried drift has narrowed-candidate coverage in this report"
        )
    elif runtime_only_blocking_missing_candidate_bucket_count == runtime_only_blocking_bucket_count:
        runtime_only_blocking_candidate_coverage_status = "none_covered"
        runtime_only_blocking_candidate_coverage_summary = (
            "runtime-only seam blockers exist outside the carried drift, but none of them carries narrowed-candidate coverage in this report yet"
        )
    else:
        runtime_only_blocking_candidate_coverage_status = "incomplete"
        runtime_only_blocking_candidate_coverage_summary = (
            "some runtime-only seam blockers outside the carried drift still lack narrowed-candidate coverage in this report"
        )

    if not runtime_only_blocking_bucket_keys:
        runtime_only_blocking_narrowing_status = "no_runtime_only_blockers"
        runtime_only_blocking_narrowing_summary = (
            "no runtime-only seam blockers sit outside the carried contract drift"
        )
        runtime_only_blocking_next_action = (
            "no separate runtime-only narrowing move is needed outside the carried contract drift"
        )
    elif not candidate_evidence_present:
        runtime_only_blocking_narrowing_status = "candidate_status_unavailable"
        if statusless_key_only_conflicting_runtime_only_candidate_bucket_keys:
            runtime_only_blocking_narrowing_summary = (
                "runtime-only seam blockers exist, but at least one statusless carried coverage line still conflicts between ready and unresolved narrowed-candidate carry"
            )
            runtime_only_blocking_next_action = (
                "refresh a non-statusless narrowed-candidate review line for the conflicting runtime-only seam blockers on the next family report"
            )
        else:
            runtime_only_blocking_narrowing_summary = (
                "runtime-only seam blockers exist, but this report does not carry narrowed-candidate status for them yet"
            )
            runtime_only_blocking_next_action = (
                "refresh narrowed-candidate status for the runtime-only seam blockers on the next family report"
            )
    elif runtime_only_blocking_missing_candidate_bucket_count == runtime_only_blocking_bucket_count:
        runtime_only_blocking_narrowing_status = "runtime_only_blockers_missing_candidate_status"
        runtime_only_blocking_narrowing_summary = (
            "runtime-only seam blockers exist outside the carried drift, but none of them carries narrowed-candidate coverage in this report yet"
        )
        runtime_only_blocking_next_action = render_surface_list(
            runtime_only_blocking_missing_candidate_bucket_next_actions
        )
    elif runtime_only_blocking_ready_bucket_count == runtime_only_blocking_bucket_count:
        runtime_only_blocking_narrowing_status = "all_runtime_only_blockers_ready"
        runtime_only_blocking_narrowing_summary = (
            "every runtime-only seam blocker outside the carried drift already has a stable or dominant narrowed-target representative"
        )
        runtime_only_blocking_next_action = (
            "runtime-only blockers already have narrowed-target representatives, so focus next review on carried drift or the surviving family mismatch instead"
        )
    elif runtime_only_blocking_missing_candidate_bucket_count > 0:
        runtime_only_blocking_narrowing_status = "runtime_only_blockers_incomplete_candidate_coverage"
        if (
            runtime_only_blocking_ready_bucket_count > 0
            and runtime_only_blocking_unresolved_bucket_count > 0
        ):
            runtime_only_blocking_narrowing_summary = (
                "some runtime-only seam blockers outside the carried drift already have narrowed-target representatives, some still need more review, and some still lack narrowed-candidate coverage in this report"
            )
        elif runtime_only_blocking_ready_bucket_count > 0:
            runtime_only_blocking_narrowing_summary = (
                "some runtime-only seam blockers outside the carried drift already have narrowed-target representatives, while others still lack narrowed-candidate coverage in this report"
            )
        elif runtime_only_blocking_unresolved_bucket_count > 0:
            runtime_only_blocking_narrowing_summary = (
                "some runtime-only seam blockers outside the carried drift still need more narrowed-target review, while others still lack narrowed-candidate coverage in this report"
            )
        else:
            runtime_only_blocking_narrowing_summary = (
                "runtime-only seam blockers outside the carried drift still lack narrowed-candidate coverage in this report"
            )
        runtime_only_blocking_next_action_lines = list(
            dict.fromkeys(
                runtime_only_blocking_missing_candidate_bucket_next_actions
                + runtime_only_blocking_unresolved_bucket_next_actions
            )
        )
        runtime_only_blocking_next_action = (
            render_surface_list(runtime_only_blocking_next_action_lines)
            if runtime_only_blocking_next_action_lines
            else "refresh or complete narrowed-candidate coverage for the runtime-only seam blockers before narrowing this family"
        )
    elif runtime_only_blocking_ready_bucket_count == 0:
        runtime_only_blocking_narrowing_status = "runtime_only_blockers_unresolved"
        runtime_only_blocking_narrowing_summary = (
            "every runtime-only seam blocker outside the carried drift still needs more narrowed-target review"
        )
        runtime_only_blocking_next_action = (
            render_surface_list(runtime_only_blocking_unresolved_bucket_next_actions)
            if runtime_only_blocking_unresolved_bucket_next_actions
            else "resolve the runtime-only seam blockers directly before narrowing this family"
        )
    else:
        runtime_only_blocking_narrowing_status = "runtime_only_blockers_mixed_readiness"
        runtime_only_blocking_narrowing_summary = (
            "some runtime-only seam blockers outside the carried drift already have narrowed-target representatives, while others still need more review"
        )
        runtime_only_blocking_next_action = (
            render_surface_list(runtime_only_blocking_unresolved_bucket_next_actions)
            if runtime_only_blocking_unresolved_bucket_next_actions
            else "finish the unresolved runtime-only seam blockers before treating the runtime-only lane as fully narrowed"
        )

    runtime_blocking_changed_bucket_count = len(runtime_blocking_changed_bucket_keys)
    freeze_only_changed_bucket_count = len(freeze_only_changed_bucket_keys)
    changed_bucket_count = len(changed_bucket_keys)
    if not changed_bucket_keys and not blocking_bucket_keys:
        changed_runtime_overlap_status = "no_changed_or_runtime_blocking_buckets"
        changed_runtime_overlap_summary = (
            "the carried contract does not drift and the checked family does not currently report runtime-blocking seam buckets"
        )
    elif not changed_bucket_keys:
        changed_runtime_overlap_status = "runtime_only"
        changed_runtime_overlap_summary = (
            "the carried contract does not drift, and every remaining blocker belongs only to runtime retarget review"
        )
    elif not blocking_bucket_keys:
        changed_runtime_overlap_status = "freeze_only"
        changed_runtime_overlap_summary = (
            "the carried contract drifts, but none of that drift is currently blocking runtime retarget"
        )
    elif runtime_blocking_changed_bucket_count == 0:
        changed_runtime_overlap_status = "disjoint"
        changed_runtime_overlap_summary = (
            "the carried contract drift is fully separate from the seam buckets still blocking runtime retarget"
        )
    elif (
        runtime_blocking_changed_bucket_count == changed_bucket_count
        and runtime_only_blocking_bucket_count == 0
    ):
        changed_runtime_overlap_status = "identical"
        changed_runtime_overlap_summary = (
            "every carried drift bucket is still one of the seam buckets blocking runtime retarget"
        )
    else:
        changed_runtime_overlap_status = "partial_overlap"
        changed_runtime_overlap_summary = (
            "some carried drift buckets still block runtime retarget, while others belong only to freeze review or only to runtime review"
        )

    decision["blocking_bucket_keys"] = blocking_bucket_keys
    decision["blocking_bucket_labels"] = [
        compatibility_target_bucket_label(bucket_key) for bucket_key in blocking_bucket_keys
    ]
    decision["runtime_blocking_changed_bucket_keys"] = runtime_blocking_changed_bucket_keys
    decision["runtime_blocking_changed_bucket_labels"] = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in runtime_blocking_changed_bucket_keys
    ]
    decision["runtime_blocking_changed_bucket_review_lines"] = (
        runtime_blocking_changed_bucket_review_lines
    )
    decision["freeze_only_changed_bucket_keys"] = freeze_only_changed_bucket_keys
    decision["freeze_only_changed_bucket_labels"] = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in freeze_only_changed_bucket_keys
    ]
    decision["runtime_only_blocking_bucket_keys"] = runtime_only_blocking_bucket_keys
    decision["runtime_only_blocking_bucket_labels"] = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in runtime_only_blocking_bucket_keys
    ]
    decision["runtime_only_blocking_bucket_review_lines"] = (
        runtime_only_blocking_bucket_review_lines
    )
    decision["runtime_only_blocking_ready_bucket_keys"] = ready_bucket_keys
    decision["runtime_only_blocking_ready_bucket_labels"] = [
        compatibility_target_bucket_label(bucket_key) for bucket_key in ready_bucket_keys
    ]
    decision["runtime_only_blocking_ready_bucket_review_lines"] = (
        runtime_only_blocking_ready_bucket_review_lines
    )
    decision["runtime_only_blocking_ready_bucket_next_actions"] = (
        runtime_only_blocking_ready_bucket_next_actions
    )
    decision["runtime_only_blocking_unresolved_bucket_keys"] = unresolved_bucket_keys
    decision["runtime_only_blocking_unresolved_bucket_labels"] = [
        compatibility_target_bucket_label(bucket_key) for bucket_key in unresolved_bucket_keys
    ]
    decision["runtime_only_blocking_unresolved_bucket_review_lines"] = (
        runtime_only_blocking_unresolved_bucket_review_lines
    )
    decision["runtime_only_blocking_unresolved_bucket_next_actions"] = (
        runtime_only_blocking_unresolved_bucket_next_actions
    )
    decision["runtime_only_blocking_missing_candidate_bucket_keys"] = (
        missing_candidate_bucket_keys if candidate_evidence_present else []
    )
    decision["runtime_only_blocking_missing_candidate_bucket_labels"] = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in (missing_candidate_bucket_keys if candidate_evidence_present else [])
    ]
    decision["runtime_only_blocking_missing_candidate_bucket_review_lines"] = (
        runtime_only_blocking_missing_candidate_bucket_review_lines
        if candidate_evidence_present
        else []
    )
    decision["runtime_only_blocking_missing_candidate_bucket_next_actions"] = (
        runtime_only_blocking_missing_candidate_bucket_next_actions
        if candidate_evidence_present
        else []
    )
    decision["runtime_only_blocking_bucket_coverage_lines"] = (
        runtime_only_blocking_bucket_coverage_lines if candidate_evidence_present else []
    )
    decision["runtime_only_blocking_bucket_count"] = runtime_only_blocking_bucket_count
    decision["runtime_only_blocking_ready_bucket_count"] = (
        runtime_only_blocking_ready_bucket_count
    )
    decision["runtime_only_blocking_unresolved_bucket_count"] = (
        runtime_only_blocking_unresolved_bucket_count
    )
    decision["runtime_only_blocking_missing_candidate_bucket_count"] = (
        runtime_only_blocking_missing_candidate_bucket_count if candidate_evidence_present else 0
    )
    decision["runtime_only_blocking_candidate_coverage_status"] = (
        runtime_only_blocking_candidate_coverage_status
    )
    decision["runtime_only_blocking_candidate_coverage_summary"] = (
        runtime_only_blocking_candidate_coverage_summary
    )
    decision["runtime_only_blocking_narrowing_status"] = runtime_only_blocking_narrowing_status
    decision["runtime_only_blocking_narrowing_summary"] = (
        runtime_only_blocking_narrowing_summary
    )
    decision["runtime_only_blocking_next_action"] = runtime_only_blocking_next_action
    decision["changed_bucket_keys"] = changed_bucket_keys
    decision["changed_bucket_count"] = changed_bucket_count
    decision["changed_bucket_transition_summaries"] = changed_bucket_transition_summaries
    decision["exact_changed_bucket_lines"] = exact_changed_bucket_lines
    decision["focus_changed_bucket_transition_lines"] = (
        focus_changed_bucket_transition_lines
    )
    decision["changed_field_counts"] = changed_field_counts
    decision["changed_field_profile"] = changed_field_profile
    decision["metadata_only_changed_bucket_keys"] = metadata_only_changed_bucket_keys
    decision["metadata_only_changed_bucket_count"] = len(metadata_only_changed_bucket_keys)
    decision["representative_state_changed_bucket_keys"] = (
        representative_state_changed_bucket_keys
    )
    decision["representative_state_changed_bucket_count"] = len(
        representative_state_changed_bucket_keys
    )
    decision["change_classification_source"] = change_classification_source
    decision["change_classification_detail_complete"] = (
        change_classification_detail_complete
    )
    decision["change_review_summary"] = change_review_summary
    decision["focus_change_review_summary"] = focus_change_review_summary
    decision["contract_change_signal"] = contract_change_signal
    decision["runtime_blocking_changed_bucket_count"] = (
        runtime_blocking_changed_bucket_count
    )
    decision["freeze_only_changed_bucket_count"] = freeze_only_changed_bucket_count
    decision["changed_runtime_overlap_status"] = changed_runtime_overlap_status
    decision["changed_runtime_overlap_summary"] = changed_runtime_overlap_summary
    return decision


def summarize_branch_selector_compatibility_target_contract_key(
    bucket_contracts: list[dict[str, Any]] | None,
) -> str | None:
    normalized_parts: list[str] = []
    for contract in bucket_contracts or []:
        bucket_key = str(contract.get("bucket_key") or "<none>")
        state_label = normalize_branch_selector_compatibility_target_contract_label(
            contract.get("state_label") or contract.get("state_label_preview")
        )
        context_state_label = normalize_branch_selector_compatibility_target_contract_label(
            contract.get("context_state_label") or contract.get("context_state_label_preview")
        )
        if context_state_label != "<none>":
            context_bucket_key = normalize_branch_selector_compatibility_target_contract_label(
                contract.get("context_bucket_key")
            )
            normalized_parts.append(
                f"{bucket_key}[{context_bucket_key}={context_state_label}]={state_label}"
            )
        else:
            normalized_parts.append(f"{bucket_key}={state_label}")
    return " | ".join(normalized_parts) if normalized_parts else None


def normalize_branch_selector_compatibility_target_contract_state_map_entry(
    bucket_key: Any,
    value: dict[str, Any] | None,
) -> dict[str, Any]:
    bucket_key = str(bucket_key or "<none>")
    value = value or {}
    bucket_label = str(value.get("bucket_label") or compatibility_target_bucket_label(bucket_key))
    normalized_state_label = normalize_branch_selector_compatibility_target_contract_label(
        value.get("state_label") or value.get("state_label_preview")
    )
    normalized_context_bucket_key = normalize_branch_selector_compatibility_target_contract_label(
        value.get("context_bucket_key")
    )
    normalized_context_bucket_label = normalize_branch_selector_compatibility_target_contract_label(
        value.get("context_bucket_label")
    )
    normalized_context_state_label = normalize_branch_selector_compatibility_target_contract_label(
        value.get("context_state_label") or value.get("context_state_label_preview")
    )
    candidate_status = str(value.get("candidate_status") or "<none>")
    try:
        bundle_count = int(value.get("bundle_count") or 0)
    except (TypeError, ValueError):
        bundle_count = 0
    return {
        "bucket_key": bucket_key,
        "bucket_label": bucket_label,
        "state_label": normalized_state_label,
        "candidate_status": candidate_status,
        "bundle_count": bundle_count,
        "context_bucket_key": normalized_context_bucket_key,
        "context_bucket_label": normalized_context_bucket_label,
        "context_state_label": normalized_context_state_label,
    }


def summarize_branch_selector_compatibility_target_contract_state_map(
    bucket_contracts: list[dict[str, Any]] | None,
) -> dict[str, dict[str, Any]]:
    state_map: dict[str, dict[str, Any]] = {}
    for contract in bucket_contracts or []:
        bucket_key = str(contract.get("bucket_key") or "<none>")
        state_map[bucket_key] = normalize_branch_selector_compatibility_target_contract_state_map_entry(
            bucket_key,
            contract,
        )
    return state_map


def branch_selector_compatibility_target_contract_bucket_requires_context(bucket_key: Any) -> bool:
    return str(bucket_key or "<none>") in {"later_query_drift"}


def branch_selector_compatibility_target_contract_entry_has_any_context_metadata(
    entry: dict[str, Any] | None,
) -> bool:
    entry = entry or {}
    return any(
        str(entry.get(field_name) or "<none>") != "<none>"
        for field_name in ("context_bucket_key", "context_bucket_label", "context_state_label")
    )


def branch_selector_compatibility_target_contract_entry_has_exact_context_metadata(
    entry: dict[str, Any] | None,
) -> bool:
    entry = entry or {}
    return all(
        str(entry.get(field_name) or "<none>") != "<none>"
        for field_name in ("context_bucket_key", "context_bucket_label", "context_state_label")
    )


def summarize_branch_selector_compatibility_target_contract_state_map_from_narrowing(
    narrowing: dict[str, Any] | None,
) -> tuple[dict[str, dict[str, Any]], str]:
    narrowing = narrowing or {}
    raw_state_map = narrowing.get("contract_state_map")
    if isinstance(raw_state_map, dict) and raw_state_map:
        normalized_state_map = {
            str(bucket_key or "<none>"): normalize_branch_selector_compatibility_target_contract_state_map_entry(
                bucket_key,
                value if isinstance(value, dict) else {},
            )
            for bucket_key, value in raw_state_map.items()
        }
        if normalized_state_map:
            return normalized_state_map, "contract_state_map"

    bucket_contracts = narrowing.get("bucket_contracts") or []
    derived_state_map = summarize_branch_selector_compatibility_target_contract_state_map(bucket_contracts)
    if derived_state_map:
        return derived_state_map, "bucket_contracts"

    return {}, "missing"


def summarize_branch_selector_compatibility_target_contract_bucket_map(
    bucket_contracts: list[dict[str, Any]] | None,
) -> dict[str, dict[str, Any]]:
    return summarize_branch_selector_compatibility_target_contract_state_map(bucket_contracts)


def summarize_branch_selector_compatibility_target_contract_entry_changed_fields(
    previous_entry: dict[str, Any] | None,
    current_entry: dict[str, Any] | None,
) -> list[str]:
    previous_entry = previous_entry or {}
    current_entry = current_entry or {}

    changed_fields: list[str] = []
    if str(previous_entry.get("state_label") or "<none>") != str(current_entry.get("state_label") or "<none>"):
        changed_fields.append("state_label")
    if (
        str(previous_entry.get("context_bucket_key") or "<none>")
        != str(current_entry.get("context_bucket_key") or "<none>")
        or str(previous_entry.get("context_bucket_label") or "<none>")
        != str(current_entry.get("context_bucket_label") or "<none>")
    ):
        changed_fields.append("context_bucket")
    if str(previous_entry.get("context_state_label") or "<none>") != str(current_entry.get("context_state_label") or "<none>"):
        changed_fields.append("context_state")
    if str(previous_entry.get("candidate_status") or "<none>") != str(current_entry.get("candidate_status") or "<none>"):
        changed_fields.append("candidate_status")

    try:
        previous_bundle_count = int(previous_entry.get("bundle_count") or 0)
    except (TypeError, ValueError):
        previous_bundle_count = 0
    try:
        current_bundle_count = int(current_entry.get("bundle_count") or 0)
    except (TypeError, ValueError):
        current_bundle_count = 0
    if previous_bundle_count != current_bundle_count:
        changed_fields.append("bundle_count")

    return changed_fields


def branch_selector_compatibility_target_contract_field_labels() -> dict[str, str]:
    return {
        "state_label": "state label",
        "context_bucket": "context bucket",
        "context_state": "context state",
        "candidate_status": "candidate status",
        "bundle_count": "bundle count",
    }


def branch_selector_compatibility_target_contract_ordered_field_names() -> list[str]:
    return [
        "state_label",
        "context_bucket",
        "context_state",
        "candidate_status",
        "bundle_count",
    ]


def render_branch_selector_compatibility_target_contract_changed_fields(changed_fields: list[str] | None) -> str:
    field_labels = branch_selector_compatibility_target_contract_field_labels()
    ordered_field_names = branch_selector_compatibility_target_contract_ordered_field_names()
    normalized_fields = [str(field) for field in (changed_fields or []) if str(field)]
    rendered = [
        field_labels[field_name]
        for field_name in ordered_field_names
        if field_name in normalized_fields
    ]
    rendered.extend(
        field_name for field_name in normalized_fields if field_name not in ordered_field_names
    )
    return render_surface_list(rendered)


def render_branch_selector_compatibility_target_contract_changed_field_counts(
    changed_field_counts: dict[str, Any] | None,
) -> str:
    field_labels = branch_selector_compatibility_target_contract_field_labels()
    ordered_field_names = branch_selector_compatibility_target_contract_ordered_field_names()
    normalized_counts: dict[str, int] = {}
    for field_name, count in (changed_field_counts or {}).items():
        normalized_field_name = str(field_name).strip()
        if not normalized_field_name:
            continue
        try:
            normalized_count = int(count)
        except (TypeError, ValueError):
            continue
        if normalized_count <= 0:
            continue
        normalized_counts[normalized_field_name] = normalized_count

    rendered = [
        f"{field_labels[field_name]}={normalized_counts[field_name]}"
        for field_name in ordered_field_names
        if field_name in normalized_counts
    ]
    rendered.extend(
        f"{field_name}={normalized_counts[field_name]}"
        for field_name in sorted(normalized_counts)
        if field_name not in ordered_field_names
    )
    return ", ".join(rendered)


def summarize_branch_selector_compatibility_target_contract_changed_field_profile(
    changed_field_counts: dict[str, Any] | None,
) -> str:
    normalized_field_names: set[str] = set()
    for field_name, count in (changed_field_counts or {}).items():
        normalized_field_name = str(field_name).strip()
        if not normalized_field_name:
            continue
        try:
            normalized_count = int(count)
        except (TypeError, ValueError):
            continue
        if normalized_count <= 0:
            continue
        normalized_field_names.add(normalized_field_name)
    if not normalized_field_names:
        return "<none>"

    metadata_field_names = {"candidate_status", "bundle_count"}
    representative_field_names = {"state_label", "context_bucket", "context_state"}

    if normalized_field_names <= metadata_field_names:
        if normalized_field_names == {"bundle_count"}:
            return "bundle_count_only"
        if normalized_field_names == {"candidate_status"}:
            return "candidate_status_only"
        if normalized_field_names == {"candidate_status", "bundle_count"}:
            return "candidate_status_and_bundle_count"
        return "metadata_only"

    if normalized_field_names <= representative_field_names:
        return "representative_state_only"

    if (
        normalized_field_names <= (representative_field_names | metadata_field_names)
        and normalized_field_names & representative_field_names
    ):
        return "representative_state_and_metadata"

    return "mixed_fields"


def summarize_branch_selector_compatibility_target_contract_changed_field_counts_from_details(
    changed_bucket_details: list[dict[str, Any]] | None,
) -> dict[str, int]:
    changed_field_counts: dict[str, int] = {}
    for detail in changed_bucket_details or []:
        if not isinstance(detail, dict):
            continue
        for field_name in (detail.get("changed_fields") or []):
            normalized_field_name = str(field_name).strip()
            if not normalized_field_name:
                continue
            changed_field_counts[normalized_field_name] = (
                changed_field_counts.get(normalized_field_name, 0) + 1
            )
    return changed_field_counts


def resolve_branch_selector_compatibility_target_contract_changed_field_counts(
    *,
    stored_counts: dict[str, Any] | None,
    changed_bucket_details: list[dict[str, Any]] | None,
    prefer_recomputed: bool = True,
) -> dict[str, int]:
    recomputed_counts = (
        summarize_branch_selector_compatibility_target_contract_changed_field_counts_from_details(
            changed_bucket_details
        )
    )
    if prefer_recomputed and recomputed_counts:
        return recomputed_counts

    normalized_counts: dict[str, int] = {}
    for field_name, count in (stored_counts or {}).items():
        normalized_field_name = str(field_name).strip()
        if not normalized_field_name:
            continue
        try:
            normalized_count = int(count)
        except (TypeError, ValueError):
            continue
        if normalized_count <= 0:
            continue
        normalized_counts[normalized_field_name] = normalized_count
    if normalized_counts:
        return normalized_counts

    return recomputed_counts


def resolve_branch_selector_compatibility_target_contract_changed_field_profile(
    *,
    stored_profile: str | None,
    changed_field_counts: dict[str, Any] | None,
    prefer_recomputed: bool = True,
) -> str:
    recomputed_profile = summarize_branch_selector_compatibility_target_contract_changed_field_profile(
        changed_field_counts
    )
    if prefer_recomputed and recomputed_profile != "<none>":
        return recomputed_profile

    normalized_stored_profile = str(stored_profile or "").strip()
    if normalized_stored_profile:
        return normalized_stored_profile

    return recomputed_profile


def summarize_branch_selector_compatibility_target_contract_bucket_keys_from_details(
    bucket_details: list[dict[str, Any]] | None,
) -> list[str]:
    return order_compatibility_target_bucket_keys(
        str(detail.get("bucket_key") or "").strip()
        for detail in (bucket_details or [])
        if isinstance(detail, dict)
    )


def resolve_branch_selector_compatibility_target_contract_bucket_keys(
    *,
    stored_keys: list[str] | None,
    bucket_details: list[dict[str, Any]] | None,
) -> list[str]:
    if bucket_details:
        return summarize_branch_selector_compatibility_target_contract_bucket_keys_from_details(
            bucket_details
        )

    return order_compatibility_target_bucket_keys(stored_keys)


def resolve_branch_selector_compatibility_target_contract_changed_bucket_keys(
    *,
    stored_keys: list[str] | None,
    stored_lines: list[str] | None,
    changed_bucket_details: list[dict[str, Any]] | None,
) -> list[str]:
    detail_bucket_keys = summarize_branch_selector_compatibility_target_contract_bucket_keys_from_details(
        changed_bucket_details
    )
    stored_bucket_keys = order_compatibility_target_bucket_keys(stored_keys)
    stored_line_bucket_keys = summarize_bucket_keys_from_prefixed_surface_lines(
        [str(line) for line in (stored_lines or []) if str(line).strip()]
    )
    carried_bucket_keys = (
        stored_line_bucket_keys if stored_line_bucket_keys else stored_bucket_keys
    )
    if detail_bucket_keys and carried_bucket_keys:
        return order_compatibility_target_bucket_keys(
            list(dict.fromkeys(carried_bucket_keys + detail_bucket_keys))
        )
    if detail_bucket_keys:
        return detail_bucket_keys

    return carried_bucket_keys


def summarize_branch_selector_compatibility_target_contract_changed_bucket_detail_coverage_complete(
    changed_bucket_keys: list[str] | None,
    changed_bucket_details: list[dict[str, Any]] | None,
) -> bool:
    normalized_changed_bucket_keys = order_compatibility_target_bucket_keys(
        changed_bucket_keys
    )
    detail_bucket_keys = summarize_branch_selector_compatibility_target_contract_bucket_keys_from_details(
        changed_bucket_details
    )
    if not normalized_changed_bucket_keys:
        return not detail_bucket_keys
    if not detail_bucket_keys:
        return False

    return (
        summarize_compatibility_target_bucket_key_overlap(
            normalized_changed_bucket_keys,
            detail_bucket_keys,
        )
        == normalized_changed_bucket_keys
    )


def summarize_branch_selector_compatibility_target_contract_detail_changed_fields(
    detail: dict[str, Any] | None,
) -> list[str]:
    detail = detail or {}
    return [
        str(field_name).strip()
        for field_name in (detail.get("changed_fields") or [])
        if str(field_name).strip()
    ]


def branch_selector_compatibility_target_contract_representative_field_names() -> set[str]:
    return {"state_label", "context_bucket", "context_state"}


def branch_selector_compatibility_target_contract_detail_supports_change_classification(
    detail: dict[str, Any] | None,
) -> bool:
    detail = detail or {}
    if detail.get("metadata_only") is not None:
        return True
    if summarize_branch_selector_compatibility_target_contract_detail_changed_fields(detail):
        return True

    comparable_field_names = [
        "previous_state_label",
        "current_state_label",
        "previous_context_bucket_label",
        "current_context_bucket_label",
        "previous_context_state_label",
        "current_context_state_label",
        "previous_candidate_status",
        "current_candidate_status",
        "previous_bundle_count",
        "current_bundle_count",
    ]
    return any(detail.get(field_name) is not None for field_name in comparable_field_names)


def summarize_branch_selector_compatibility_target_contract_detail_has_representative_state_change(
    detail: dict[str, Any] | None,
) -> bool:
    detail = detail or {}
    changed_fields = summarize_branch_selector_compatibility_target_contract_detail_changed_fields(detail)
    representative_field_names = (
        branch_selector_compatibility_target_contract_representative_field_names()
    )
    if changed_fields:
        return any(field_name in representative_field_names for field_name in changed_fields)

    representative_field_pairs = [
        ("previous_state_label", "current_state_label"),
        ("previous_context_bucket_label", "current_context_bucket_label"),
        ("previous_context_state_label", "current_context_state_label"),
    ]
    for previous_key, current_key in representative_field_pairs:
        previous_value = detail.get(previous_key)
        current_value = detail.get(current_key)
        if previous_value is None and current_value is None:
            continue
        if previous_value != current_value:
            return True

    if detail.get("metadata_only") is not None:
        return not bool(detail.get("metadata_only"))
    return False


def summarize_branch_selector_compatibility_target_contract_detail_is_metadata_only(
    detail: dict[str, Any] | None,
) -> bool:
    detail = detail or {}
    if detail.get("metadata_only") is not None:
        return bool(detail.get("metadata_only"))

    if summarize_branch_selector_compatibility_target_contract_detail_has_representative_state_change(
        detail
    ):
        return False

    changed_fields = summarize_branch_selector_compatibility_target_contract_detail_changed_fields(detail)
    if changed_fields:
        representative_field_names = (
            branch_selector_compatibility_target_contract_representative_field_names()
        )
        return not any(field_name in representative_field_names for field_name in changed_fields)

    metadata_field_pairs = [
        ("previous_candidate_status", "current_candidate_status"),
        ("previous_bundle_count", "current_bundle_count"),
    ]
    return any(
        detail.get(previous_key) != detail.get(current_key)
        for previous_key, current_key in metadata_field_pairs
        if detail.get(previous_key) is not None or detail.get(current_key) is not None
    )


def summarize_branch_selector_compatibility_target_contract_metadata_only_changed_bucket_keys_from_details(
    changed_bucket_details: list[dict[str, Any]] | None,
) -> list[str]:
    return order_compatibility_target_bucket_keys(
        str(detail.get("bucket_key") or "").strip()
        for detail in (changed_bucket_details or [])
        if isinstance(detail, dict)
        and summarize_branch_selector_compatibility_target_contract_detail_is_metadata_only(detail)
    )


def resolve_branch_selector_compatibility_target_contract_metadata_only_changed_bucket_keys(
    *,
    stored_keys: list[str] | None,
    changed_bucket_details: list[dict[str, Any]] | None,
    prefer_stored_backfill: bool = False,
) -> list[str]:
    detail_classification_complete = False
    detail_keys = []
    if changed_bucket_details and all(
        branch_selector_compatibility_target_contract_detail_supports_change_classification(detail)
        for detail in changed_bucket_details
    ):
        detail_classification_complete = True
        detail_keys = summarize_branch_selector_compatibility_target_contract_metadata_only_changed_bucket_keys_from_details(
            changed_bucket_details
        )

    normalized_stored_keys = order_compatibility_target_bucket_keys(stored_keys)
    if prefer_stored_backfill and normalized_stored_keys:
        return order_compatibility_target_bucket_keys(
            list(dict.fromkeys(normalized_stored_keys + detail_keys))
        )
    if detail_classification_complete:
        return detail_keys

    return normalized_stored_keys


def summarize_branch_selector_compatibility_target_contract_representative_state_changed_bucket_keys_from_details(
    changed_bucket_details: list[dict[str, Any]] | None,
) -> list[str]:
    return order_compatibility_target_bucket_keys(
        str(detail.get("bucket_key") or "").strip()
        for detail in (changed_bucket_details or [])
        if isinstance(detail, dict)
        and summarize_branch_selector_compatibility_target_contract_detail_has_representative_state_change(
            detail
        )
    )


def resolve_branch_selector_compatibility_target_contract_representative_state_changed_bucket_keys(
    *,
    stored_keys: list[str] | None,
    changed_bucket_details: list[dict[str, Any]] | None,
    prefer_stored_backfill: bool = False,
) -> list[str]:
    detail_classification_complete = False
    detail_keys = []
    if changed_bucket_details and all(
        branch_selector_compatibility_target_contract_detail_supports_change_classification(detail)
        for detail in changed_bucket_details
    ):
        detail_classification_complete = True
        detail_keys = summarize_branch_selector_compatibility_target_contract_representative_state_changed_bucket_keys_from_details(
            changed_bucket_details
        )

    normalized_stored_keys = order_compatibility_target_bucket_keys(stored_keys)
    if prefer_stored_backfill and normalized_stored_keys:
        return order_compatibility_target_bucket_keys(
            list(dict.fromkeys(normalized_stored_keys + detail_keys))
        )
    if detail_classification_complete:
        return detail_keys

    return normalized_stored_keys


def summarize_branch_selector_compatibility_target_contract_change_classification_detail_complete(
    changed_bucket_details: list[dict[str, Any]] | None,
) -> bool:
    return bool(changed_bucket_details) and all(
        branch_selector_compatibility_target_contract_detail_supports_change_classification(detail)
        for detail in changed_bucket_details
    )


def resolve_branch_selector_compatibility_target_contract_change_classification_source(
    *,
    changed_bucket_details: list[dict[str, Any]] | None,
    stored_metadata_only_changed_bucket_keys: list[str] | None,
    stored_representative_state_changed_bucket_keys: list[str] | None,
) -> str:
    if summarize_branch_selector_compatibility_target_contract_change_classification_detail_complete(
        changed_bucket_details
    ):
        return "details"

    has_stored_classification = bool(
        order_compatibility_target_bucket_keys(stored_metadata_only_changed_bucket_keys)
        or order_compatibility_target_bucket_keys(
            stored_representative_state_changed_bucket_keys
        )
    )
    if has_stored_classification:
        return "stored_fields"

    return "<none>"


def resolve_branch_selector_compatibility_target_contract_bucket_count(
    *,
    stored_count: Any,
    bucket_keys: list[str] | None,
    prefer_recomputed_count: bool,
) -> int:
    if prefer_recomputed_count:
        return len(bucket_keys or [])

    try:
        normalized_count = int(stored_count or 0)
    except (TypeError, ValueError):
        normalized_count = 0
    normalized_count = max(normalized_count, 0)
    if normalized_count > 0 or not bucket_keys:
        return normalized_count

    return len(bucket_keys or [])


def render_branch_selector_compatibility_target_contract_changed_bucket_transition_summaries(
    changed_bucket_details: list[dict[str, Any]] | None,
) -> list[str]:
    rendered: list[str] = []
    for detail in changed_bucket_details or []:
        if not isinstance(detail, dict):
            continue
        bucket_label = str(detail.get("bucket_label") or detail.get("bucket_key") or "<none>")
        transitions = [
            str(transition)
            for transition in (detail.get("changed_field_transitions") or [])
            if str(transition)
        ]
        if transitions:
            rendered.append(f"{bucket_label} ({'; '.join(transitions)})")
        else:
            rendered.append(bucket_label)
    return rendered


def summarize_branch_selector_compatibility_target_contract_changed_bucket_transition_summary_map(
    changed_bucket_details: list[dict[str, Any]] | None,
) -> dict[str, str]:
    summary_map: dict[str, str] = {}
    for detail in changed_bucket_details or []:
        if not isinstance(detail, dict):
            continue
        bucket_key = str(detail.get("bucket_key") or "").strip()
        if not bucket_key:
            continue
        bucket_label = str(detail.get("bucket_label") or bucket_key or "<none>")
        transitions = [
            str(transition)
            for transition in (detail.get("changed_field_transitions") or [])
            if str(transition)
        ]
        if transitions:
            summary_map[bucket_key] = f"{bucket_label} ({'; '.join(transitions)})"
        else:
            summary_map[bucket_key] = bucket_label
    return summary_map


def resolve_branch_selector_compatibility_target_contract_changed_bucket_transition_summaries(
    *,
    stored_summaries: list[str] | None,
    changed_bucket_details: list[dict[str, Any]] | None,
    changed_bucket_transition_summary_map: dict[str, str] | None = None,
    bucket_keys: Iterable[str] | None = None,
) -> list[str]:
    if changed_bucket_transition_summary_map:
        ordered_bucket_keys = order_compatibility_target_bucket_keys(
            bucket_keys if bucket_keys is not None else changed_bucket_transition_summary_map
        )
        rendered_summaries = [
            str(changed_bucket_transition_summary_map.get(bucket_key) or "").strip()
            for bucket_key in ordered_bucket_keys
            if str(changed_bucket_transition_summary_map.get(bucket_key) or "").strip()
        ]
        if rendered_summaries:
            return rendered_summaries

    recomputed_summaries = (
        render_branch_selector_compatibility_target_contract_changed_bucket_transition_summaries(
            changed_bucket_details
        )
    )
    if recomputed_summaries:
        return recomputed_summaries

    return [str(item).strip() for item in (stored_summaries or []) if str(item).strip()]


def resolve_branch_selector_compatibility_target_contract_changed_bucket_transition_summary_map(
    *,
    stored_summary_map: dict[str, Any] | None,
    changed_bucket_details: list[dict[str, Any]] | None,
    bucket_keys: Iterable[str] | None = None,
) -> dict[str, str]:
    normalized_stored_summary_map = {
        str(bucket_key).strip(): str(summary).strip()
        for bucket_key, summary in (stored_summary_map or {}).items()
        if str(bucket_key).strip() and str(summary).strip()
    }
    recomputed_summary_map = (
        summarize_branch_selector_compatibility_target_contract_changed_bucket_transition_summary_map(
            changed_bucket_details
        )
    )
    if not recomputed_summary_map:
        return normalized_stored_summary_map
    if not normalized_stored_summary_map:
        return recomputed_summary_map

    ordered_bucket_keys = order_compatibility_target_bucket_keys(
        bucket_keys
        if bucket_keys is not None
        else list(
            dict.fromkeys(
                list(normalized_stored_summary_map) + list(recomputed_summary_map)
            )
        )
    )
    resolved_summary_map: dict[str, str] = {}
    for bucket_key in ordered_bucket_keys:
        recomputed_summary = str(recomputed_summary_map.get(bucket_key) or "").strip()
        stored_summary = str(normalized_stored_summary_map.get(bucket_key) or "").strip()
        if recomputed_summary and stored_summary:
            if summarize_branch_selector_compatibility_target_contract_exact_changed_bucket_line_is_generic(
                bucket_key,
                f"{bucket_key}={recomputed_summary}",
            ):
                resolved_summary_map[bucket_key] = stored_summary
            else:
                resolved_summary_map[bucket_key] = recomputed_summary
            continue
        if recomputed_summary:
            resolved_summary_map[bucket_key] = recomputed_summary
            continue
        if stored_summary:
            resolved_summary_map[bucket_key] = stored_summary

    return resolved_summary_map


def render_branch_selector_compatibility_target_contract_change_review_summary(
    *,
    changed_field_profile: str | None,
    changed_field_counts: dict[str, Any] | None,
    changed_bucket_transition_summaries: list[str] | None,
) -> str:
    parts: list[str] = []
    normalized_profile = str(changed_field_profile or "").strip()
    if normalized_profile and normalized_profile != "<none>":
        parts.append(f"field-profile={normalized_profile}")

    rendered_changed_field_counts = (
        render_branch_selector_compatibility_target_contract_changed_field_counts(
            changed_field_counts
        )
    )
    if rendered_changed_field_counts:
        parts.append(f"field-counts={rendered_changed_field_counts}")

    rendered_changed_bucket_transition_summaries = render_surface_list(
        [str(item).strip() for item in (changed_bucket_transition_summaries or []) if str(item).strip()]
    )
    if rendered_changed_bucket_transition_summaries:
        parts.append(f"transitions={rendered_changed_bucket_transition_summaries}")

    return " | ".join(parts) if parts else "<none>"


def resolve_branch_selector_compatibility_target_contract_change_review_summary(
    *,
    stored_summary: str | None,
    changed_field_profile: str | None,
    changed_field_counts: dict[str, Any] | None,
    changed_bucket_transition_summaries: list[str] | None,
) -> str:
    rendered_summary = render_branch_selector_compatibility_target_contract_change_review_summary(
        changed_field_profile=changed_field_profile,
        changed_field_counts=changed_field_counts,
        changed_bucket_transition_summaries=changed_bucket_transition_summaries,
    )
    if rendered_summary != "<none>":
        return rendered_summary

    normalized_stored_summary = str(stored_summary or "").strip()
    return normalized_stored_summary or "<none>"


def render_branch_selector_compatibility_target_contract_focus_change_review_summary(
    *,
    changed_field_profile: str | None,
    changed_field_counts: dict[str, Any] | None,
    focus_changed_bucket_transition_lines: list[str] | None,
    exact_changed_bucket_lines: list[str] | None = None,
) -> str:
    parts: list[str] = []
    normalized_profile = str(changed_field_profile or "").strip()
    if normalized_profile and normalized_profile != "<none>":
        parts.append(f"field-profile={normalized_profile}")

    rendered_changed_field_counts = (
        render_branch_selector_compatibility_target_contract_changed_field_counts(
            changed_field_counts
        )
    )
    if rendered_changed_field_counts:
        parts.append(f"field-counts={rendered_changed_field_counts}")

    normalized_focus_changed_bucket_transition_lines = [
        str(item).strip()
        for item in (focus_changed_bucket_transition_lines or [])
        if str(item).strip()
    ]
    normalized_exact_changed_bucket_lines = [
        str(item).strip()
        for item in (exact_changed_bucket_lines or [])
        if str(item).strip()
    ]

    rendered_focus_changed_bucket_transition_lines = render_surface_list(
        normalized_focus_changed_bucket_transition_lines
    )
    if rendered_focus_changed_bucket_transition_lines and rendered_focus_changed_bucket_transition_lines != "<none>":
        parts.append(f"focus-lines={rendered_focus_changed_bucket_transition_lines}")
        focus_changed_bucket_transition_line_set = set(normalized_focus_changed_bucket_transition_lines)
        outside_focus_exact_changed_bucket_lines = [
            line
            for line in normalized_exact_changed_bucket_lines
            if line not in focus_changed_bucket_transition_line_set
        ]
        rendered_outside_focus_exact_changed_bucket_lines = render_surface_list(
            outside_focus_exact_changed_bucket_lines
        )
        if (
            rendered_outside_focus_exact_changed_bucket_lines
            and rendered_outside_focus_exact_changed_bucket_lines != "<none>"
        ):
            parts.append(
                "outside-focus-lines="
                f"{rendered_outside_focus_exact_changed_bucket_lines}"
            )
    else:
        rendered_exact_changed_bucket_lines = render_surface_list(
            normalized_exact_changed_bucket_lines
        )
        if rendered_exact_changed_bucket_lines and rendered_exact_changed_bucket_lines != "<none>":
            parts.append(f"exact-lines={rendered_exact_changed_bucket_lines}")

    return " | ".join(parts) if parts else "<none>"


def resolve_branch_selector_compatibility_target_contract_focus_change_review_summary(
    *,
    stored_summary: str | None,
    changed_field_profile: str | None,
    changed_field_counts: dict[str, Any] | None,
    focus_changed_bucket_transition_lines: list[str] | None,
    exact_changed_bucket_lines: list[str] | None = None,
) -> str:
    rendered_summary = render_branch_selector_compatibility_target_contract_focus_change_review_summary(
        changed_field_profile=changed_field_profile,
        changed_field_counts=changed_field_counts,
        focus_changed_bucket_transition_lines=focus_changed_bucket_transition_lines,
        exact_changed_bucket_lines=exact_changed_bucket_lines,
    )
    if rendered_summary != "<none>":
        return rendered_summary

    normalized_stored_summary = str(stored_summary or "").strip()
    return normalized_stored_summary or "<none>"


def summarize_branch_selector_compatibility_target_contract_exact_changed_bucket_line_is_generic(
    bucket_key: str,
    line: str,
) -> bool:
    summary = str(line).partition("=")[2].strip()
    if not summary:
        return True
    return summary in {bucket_key, compatibility_target_bucket_label(bucket_key)}



def resolve_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
    *,
    stored_lines: list[str] | None,
    changed_bucket_transition_summary_map: dict[str, str] | None,
    bucket_keys: Iterable[str] | None = None,
) -> list[str]:
    rendered_lines = render_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
        changed_bucket_transition_summary_map,
        bucket_keys=bucket_keys,
    )
    if rendered_lines:
        rendered_line_map = summarize_bucket_key_prefixed_surface_line_map(rendered_lines)
        stored_line_map = summarize_bucket_key_prefixed_surface_line_map(stored_lines)
        ordered_bucket_keys = order_compatibility_target_bucket_keys(
            bucket_keys if bucket_keys is not None else rendered_line_map
        )
        resolved_lines: list[str] = []
        for bucket_key in ordered_bucket_keys:
            rendered_line = rendered_line_map.get(bucket_key)
            stored_line = stored_line_map.get(bucket_key)
            if rendered_line and stored_line:
                if summarize_branch_selector_compatibility_target_contract_exact_changed_bucket_line_is_generic(
                    bucket_key,
                    rendered_line,
                ):
                    resolved_lines.append(stored_line)
                else:
                    resolved_lines.append(rendered_line)
                continue
            if rendered_line:
                resolved_lines.append(rendered_line)
                continue
            if stored_line:
                resolved_lines.append(stored_line)
        if resolved_lines:
            return resolved_lines

    return [str(item).strip() for item in (stored_lines or []) if str(item).strip()]


def summarize_branch_selector_compatibility_target_contract_entry_context_bucket_value(
    entry: dict[str, Any] | None,
) -> str:
    entry = entry or {}
    context_bucket_label = str(entry.get("context_bucket_label") or "").strip()
    if context_bucket_label:
        return context_bucket_label
    context_bucket_key = str(entry.get("context_bucket_key") or "").strip()
    if context_bucket_key:
        return context_bucket_key
    return "<none>"


def summarize_branch_selector_compatibility_target_contract_entry_changed_field_transitions(
    previous_entry: dict[str, Any] | None,
    current_entry: dict[str, Any] | None,
    changed_fields: list[str] | None = None,
) -> list[str]:
    previous_entry = previous_entry or {}
    current_entry = current_entry or {}
    normalized_changed_fields = [
        str(field_name)
        for field_name in (
            changed_fields
            or summarize_branch_selector_compatibility_target_contract_entry_changed_fields(
                previous_entry,
                current_entry,
            )
        )
        if str(field_name)
    ]
    transitions: list[str] = []
    for field_name in normalized_changed_fields:
        if field_name == "state_label":
            previous_value = str(previous_entry.get("state_label") or "<none>")
            current_value = str(current_entry.get("state_label") or "<none>")
            transitions.append(f"state label: {previous_value} -> {current_value}")
        elif field_name == "context_bucket":
            previous_value = summarize_branch_selector_compatibility_target_contract_entry_context_bucket_value(
                previous_entry
            )
            current_value = summarize_branch_selector_compatibility_target_contract_entry_context_bucket_value(
                current_entry
            )
            transitions.append(f"context bucket: {previous_value} -> {current_value}")
        elif field_name == "context_state":
            previous_value = str(previous_entry.get("context_state_label") or "<none>")
            current_value = str(current_entry.get("context_state_label") or "<none>")
            transitions.append(f"context state: {previous_value} -> {current_value}")
        elif field_name == "candidate_status":
            previous_value = str(previous_entry.get("candidate_status") or "<none>")
            current_value = str(current_entry.get("candidate_status") or "<none>")
            transitions.append(f"candidate status: {previous_value} -> {current_value}")
        elif field_name == "bundle_count":
            try:
                previous_value = int(previous_entry.get("bundle_count") or 0)
            except (TypeError, ValueError):
                previous_value = 0
            try:
                current_value = int(current_entry.get("bundle_count") or 0)
            except (TypeError, ValueError):
                current_value = 0
            transitions.append(f"bundle count: {previous_value} -> {current_value}")
        else:
            previous_value = str(previous_entry.get(field_name) or "<none>")
            current_value = str(current_entry.get(field_name) or "<none>")
            transitions.append(f"{field_name}: {previous_value} -> {current_value}")
    return transitions


def summarize_branch_selector_compatibility_target_contract_change_signal(
    *,
    status: str,
    added_bucket_keys: list[str] | None = None,
    removed_bucket_keys: list[str] | None = None,
    changed_bucket_keys: list[str] | None = None,
    metadata_only_changed_bucket_keys: list[str] | None = None,
    representative_state_changed_bucket_keys: list[str] | None = None,
) -> str:
    if status == "carried_forward_exactly":
        return "exact_match"
    if status == "no_prior_contract":
        return "continuity_unverified"
    if status != "contract_changed":
        return "<none>"

    added_bucket_keys = [str(bucket_key) for bucket_key in (added_bucket_keys or []) if str(bucket_key)]
    removed_bucket_keys = [str(bucket_key) for bucket_key in (removed_bucket_keys or []) if str(bucket_key)]
    changed_bucket_keys = [str(bucket_key) for bucket_key in (changed_bucket_keys or []) if str(bucket_key)]
    metadata_only_changed_bucket_keys = [
        str(bucket_key) for bucket_key in (metadata_only_changed_bucket_keys or []) if str(bucket_key)
    ]
    representative_state_changed_bucket_keys = [
        str(bucket_key)
        for bucket_key in (representative_state_changed_bucket_keys or [])
        if str(bucket_key)
    ]

    if added_bucket_keys or removed_bucket_keys:
        return "bucket_membership_changed"
    if changed_bucket_keys and len(metadata_only_changed_bucket_keys) == len(changed_bucket_keys):
        return "metadata_only"
    if representative_state_changed_bucket_keys and metadata_only_changed_bucket_keys:
        return "representative_and_metadata_changed"
    if representative_state_changed_bucket_keys:
        return "representative_state_changed"
    if changed_bucket_keys:
        return "other_contract_change"
    return "<none>"


def summarize_branch_selector_compatibility_target_narrowing(
    *,
    seam_buckets: list[dict[str, Any]],
    surface_summaries: list[dict[str, Any]],
    query_two_alignment: dict[str, Any],
    query_two_later_query_fanout: dict[str, Any],
    family_decision_memo: dict[str, Any],
    runtime_retarget_gate: dict[str, Any],
) -> dict[str, Any]:
    surface_summary_by_key = {
        str(summary.get("surface_key") or "<none>"): summary for summary in surface_summaries or []
    }
    open_buckets = [bucket for bucket in seam_buckets if bucket.get("is_open")]
    if runtime_retarget_gate.get("allow_runtime_retarget"):
        return {
            "status": "not_needed",
            "summary": (
                "the checked family is already stable enough for persistent-mismatch review, so no narrower compatibility target is needed before runtime triage"
            ),
            "candidate_bucket_labels": [],
            "unresolved_bucket_labels": [],
            "bucket_candidates": [],
            "next_action": "review the surviving persistent mismatch directly instead of freezing a narrower qmd sibling family first",
        }

    bucket_candidates = []
    for bucket in open_buckets:
        bucket_key = str(bucket.get("bucket_key") or "<none>")
        bucket_label = str(bucket.get("label") or "<none>")
        if bucket_key == "default_order":
            candidate = summarize_branch_selector_compatibility_target_narrowing_candidate_from_surface_summary(
                surface_summary_by_key.get("default_order")
            )
        elif bucket_key == "replay_order":
            candidate = summarize_branch_selector_compatibility_target_narrowing_candidate_from_surface_summary(
                surface_summary_by_key.get("replay_order")
            )
        elif bucket_key == "after_reset_order":
            candidate = summarize_branch_selector_compatibility_target_narrowing_candidate_from_surface_summary(
                surface_summary_by_key.get("reset_order")
            )
        elif bucket_key == "query_two":
            candidate = summarize_branch_selector_compatibility_target_narrowing_candidate_from_query_two_alignment(
                query_two_alignment
            )
        elif bucket_key == "later_query_drift":
            candidate = summarize_branch_selector_compatibility_target_narrowing_candidate_from_later_query_fanout(
                query_two_alignment,
                query_two_later_query_fanout,
            )
        else:
            candidate = {
                "bucket_label": bucket_label,
                "status": "needs_deeper_review",
                "state_label_preview": None,
                "bundle_count": 0,
                "summary": (
                    "later-query drift is still open, but this bucket currently needs deeper branch review rather than one surfaced representative state"
                ),
            }
        candidate = {
            **candidate,
            "bucket_key": bucket_key,
            "bucket_label": bucket_label,
            "is_open": True,
        }
        bucket_candidates.append(candidate)

    candidate_bucket_labels = [
        str(candidate.get("bucket_label") or "<none>")
        for candidate in bucket_candidates
        if candidate.get("status") in {"stable", "dominant"}
    ]
    unresolved_bucket_labels = [
        str(candidate.get("bucket_label") or "<none>")
        for candidate in bucket_candidates
        if candidate.get("status") not in {"stable", "dominant"}
    ]
    bucket_contracts = [
        {
            "bucket_key": str(candidate.get("bucket_key") or "<none>"),
            "bucket_label": str(candidate.get("bucket_label") or "<none>"),
            "candidate_status": str(candidate.get("status") or "<none>"),
            "state_label": candidate.get("state_label"),
            "state_label_preview": candidate.get("state_label_preview"),
            "bundle_count": int(candidate.get("bundle_count") or 0),
            "context_bucket_key": candidate.get("context_bucket_key"),
            "context_bucket_label": candidate.get("context_bucket_label"),
            "context_state_label": candidate.get("context_state_label"),
            "context_state_label_preview": candidate.get("context_state_label_preview"),
        }
        for candidate in bucket_candidates
        if candidate.get("status") in {"stable", "dominant"}
    ]
    contract_key = summarize_branch_selector_compatibility_target_contract_key(bucket_contracts)
    contract_state_map = summarize_branch_selector_compatibility_target_contract_state_map(bucket_contracts)
    open_bucket_count = len(open_buckets)
    ready_bucket_count = len(bucket_contracts)
    freeze_ready = bool(open_buckets) and not unresolved_bucket_labels

    if not open_buckets:
        status = "no_open_buckets"
        summary = "the checked family has no open seam buckets, so there is no narrower sibling target to freeze"
        next_action = "review the surviving mismatch directly"
        contract_status = "not_needed"
        contract_summary = "no bucketed compatibility target is needed because no seam buckets remain open"
        contract_next_action = "review the surviving mismatch directly"
    elif candidate_bucket_labels and not unresolved_bucket_labels:
        status = "dominant_family_candidate_ready"
        summary = (
            "same-path branch fanout still blocks runtime retargeting, but every open seam bucket already has a stable or dominant representative state that could be frozen as a narrower compatibility target"
        )
        next_action = (
            "if OpenMem only needs one checked qmd sibling family, freeze it onto the listed stable/dominant states instead of widening smart-query to imitate every sibling rerun"
        )
        contract_status = "ready_to_freeze"
        contract_summary = (
            "every open seam bucket now has an explicit stable/dominant representative state, so the narrower OpenMem compatibility target is ready to freeze"
        )
        contract_next_action = (
            "freeze the listed bucket contract as the narrower OpenMem compatibility target before another smart-query runtime retarget"
        )
    elif candidate_bucket_labels:
        status = "dominant_family_candidate_partial"
        summary = (
            "same-path branch fanout still blocks runtime retargeting, and some open seam buckets already have stable/dominant representative states, but others still need a clearer family choice first"
        )
        next_action = (
            "use the listed stable/dominant buckets as the first narrower target for OpenMem, then resolve the remaining tied buckets before treating the family as an explicit compatibility contract"
        )
        contract_status = "partial_contract"
        contract_summary = (
            "part of the narrower OpenMem compatibility target is already explicit, but unresolved seam buckets still block freezing the full contract"
        )
        contract_next_action = (
            "carry the listed bucket contract forward, then resolve the remaining unresolved seam buckets before freezing the narrower target"
        )
    else:
        status = "waiting_for_clear_dominant_family"
        summary = (
            "same-path branch fanout still blocks runtime retargeting, and none of the open seam buckets has a surfaced stable/dominant representative state yet"
        )
        next_action = (
            "keep the compatible lane frozen and wait for one dominant sibling family to emerge before narrowing the OpenMem compatibility target"
        )
        contract_status = "not_ready"
        contract_summary = (
            "the narrower OpenMem compatibility target is not explicit yet because no open seam bucket has a stable/dominant representative state"
        )
        contract_next_action = (
            "wait for at least one open seam bucket to surface a stable/dominant representative state before drafting a narrower target contract"
        )

    return {
        "status": status,
        "summary": summary,
        "candidate_bucket_labels": candidate_bucket_labels,
        "unresolved_bucket_labels": unresolved_bucket_labels,
        "bucket_candidates": bucket_candidates,
        "open_bucket_count": open_bucket_count,
        "ready_bucket_count": ready_bucket_count,
        "freeze_ready": freeze_ready,
        "contract_status": contract_status,
        "contract_summary": contract_summary,
        "contract_next_action": contract_next_action,
        "contract_key": contract_key,
        "contract_state_map": contract_state_map,
        "bucket_contracts": bucket_contracts,
        "family_classification": family_decision_memo.get("classification"),
        "next_action": next_action,
    }


def summarize_branch_selector_compatibility_target_contract_continuity(
    current_narrowing: dict[str, Any] | None,
    previous_summary: dict[str, Any] | None,
) -> dict[str, Any]:
    current_narrowing = current_narrowing or {}
    previous_summary = previous_summary or {}
    previous_narrowing = previous_summary.get("compatibility_target_narrowing")
    if not isinstance(previous_narrowing, dict):
        previous_narrowing = {}

    current_contract_key = current_narrowing.get("contract_key")
    previous_contract_key = previous_narrowing.get("contract_key")
    current_state_map, current_state_map_source = summarize_branch_selector_compatibility_target_contract_state_map_from_narrowing(
        current_narrowing
    )
    previous_state_map, previous_state_map_source = summarize_branch_selector_compatibility_target_contract_state_map_from_narrowing(
        previous_narrowing
    )
    current_bucket_map = current_state_map
    previous_bucket_map = previous_state_map
    current_state_map_available = bool(current_state_map)
    previous_state_map_available = bool(previous_state_map)

    current_bucket_keys = set(current_state_map)
    previous_bucket_keys = set(previous_state_map)
    context_sensitive_bucket_keys = sorted(
        bucket_key
        for bucket_key in (current_bucket_keys | previous_bucket_keys)
        if branch_selector_compatibility_target_contract_bucket_requires_context(bucket_key)
        or branch_selector_compatibility_target_contract_entry_has_any_context_metadata(
            current_state_map.get(bucket_key)
        )
        or branch_selector_compatibility_target_contract_entry_has_any_context_metadata(
            previous_state_map.get(bucket_key)
        )
    )
    current_missing_context_metadata_bucket_keys = sorted(
        bucket_key
        for bucket_key in context_sensitive_bucket_keys
        if not branch_selector_compatibility_target_contract_entry_has_exact_context_metadata(
            current_state_map.get(bucket_key)
        )
    )
    previous_missing_context_metadata_bucket_keys = sorted(
        bucket_key
        for bucket_key in context_sensitive_bucket_keys
        if not branch_selector_compatibility_target_contract_entry_has_exact_context_metadata(
            previous_state_map.get(bucket_key)
        )
    )
    missing_context_metadata_bucket_keys = sorted(
        set(current_missing_context_metadata_bucket_keys)
        | set(previous_missing_context_metadata_bucket_keys)
    )
    added_bucket_keys = sorted(current_bucket_keys - previous_bucket_keys)
    removed_bucket_keys = sorted(previous_bucket_keys - current_bucket_keys)
    changed_bucket_keys = sorted(
        bucket_key
        for bucket_key in (current_bucket_keys & previous_bucket_keys)
        if current_state_map.get(bucket_key) != previous_state_map.get(bucket_key)
    )
    unchanged_bucket_keys = sorted(
        bucket_key
        for bucket_key in (current_bucket_keys & previous_bucket_keys)
        if current_state_map.get(bucket_key) == previous_state_map.get(bucket_key)
    )
    changed_bucket_details = []
    changed_field_counts: dict[str, int] = {}
    metadata_only_changed_bucket_keys: list[str] = []
    representative_state_changed_bucket_keys: list[str] = []
    for bucket_key in changed_bucket_keys:
        previous_entry = previous_state_map.get(bucket_key, {})
        current_entry = current_state_map.get(bucket_key, {})
        changed_fields = summarize_branch_selector_compatibility_target_contract_entry_changed_fields(
            previous_entry,
            current_entry,
        )
        changed_field_transitions = (
            summarize_branch_selector_compatibility_target_contract_entry_changed_field_transitions(
                previous_entry,
                current_entry,
                changed_fields,
            )
        )
        for field_name in changed_fields:
            changed_field_counts[field_name] = changed_field_counts.get(field_name, 0) + 1
        if changed_fields and all(field_name in {"candidate_status", "bundle_count"} for field_name in changed_fields):
            metadata_only_changed_bucket_keys.append(bucket_key)
        if any(field_name in {"state_label", "context_bucket", "context_state"} for field_name in changed_fields):
            representative_state_changed_bucket_keys.append(bucket_key)
        changed_bucket_details.append(
            {
                "bucket_key": bucket_key,
                "bucket_label": (
                    current_bucket_map.get(bucket_key, {}).get("bucket_label")
                    or previous_bucket_map.get(bucket_key, {}).get("bucket_label")
                    or bucket_key
                ),
                "previous_state_label": previous_entry.get("state_label", "<none>"),
                "current_state_label": current_entry.get("state_label", "<none>"),
                "previous_context_bucket_label": previous_entry.get("context_bucket_label", "<none>"),
                "current_context_bucket_label": current_entry.get("context_bucket_label", "<none>"),
                "previous_context_state_label": previous_entry.get("context_state_label", "<none>"),
                "current_context_state_label": current_entry.get("context_state_label", "<none>"),
                "previous_candidate_status": previous_entry.get("candidate_status", "<none>"),
                "current_candidate_status": current_entry.get("candidate_status", "<none>"),
                "previous_bundle_count": int(previous_entry.get("bundle_count") or 0),
                "current_bundle_count": int(current_entry.get("bundle_count") or 0),
                "changed_fields": changed_fields,
                "changed_field_labels": render_branch_selector_compatibility_target_contract_changed_fields(
                    changed_fields
                ),
                "changed_field_transitions": changed_field_transitions,
                "metadata_only": bool(changed_fields)
                and all(field_name in {"candidate_status", "bundle_count"} for field_name in changed_fields),
            }
        )
    added_bucket_details = [
        {
            "bucket_key": bucket_key,
            "bucket_label": current_bucket_map.get(bucket_key, {}).get("bucket_label") or bucket_key,
            "current_state_label": current_state_map.get(bucket_key, {}).get("state_label", "<none>"),
            "current_context_bucket_label": current_state_map.get(bucket_key, {}).get(
                "context_bucket_label", "<none>"
            ),
            "current_context_state_label": current_state_map.get(bucket_key, {}).get(
                "context_state_label", "<none>"
            ),
            "current_candidate_status": current_state_map.get(bucket_key, {}).get("candidate_status", "<none>"),
            "current_bundle_count": int(current_state_map.get(bucket_key, {}).get("bundle_count") or 0),
        }
        for bucket_key in added_bucket_keys
    ]
    removed_bucket_details = [
        {
            "bucket_key": bucket_key,
            "bucket_label": previous_bucket_map.get(bucket_key, {}).get("bucket_label") or bucket_key,
            "previous_state_label": previous_state_map.get(bucket_key, {}).get("state_label", "<none>"),
            "previous_context_bucket_label": previous_state_map.get(bucket_key, {}).get(
                "context_bucket_label", "<none>"
            ),
            "previous_context_state_label": previous_state_map.get(bucket_key, {}).get(
                "context_state_label", "<none>"
            ),
            "previous_candidate_status": previous_state_map.get(bucket_key, {}).get("candidate_status", "<none>"),
            "previous_bundle_count": int(previous_state_map.get(bucket_key, {}).get("bundle_count") or 0),
        }
        for bucket_key in removed_bucket_keys
    ]
    changed_bucket_count = len(changed_bucket_keys)
    metadata_only_changed_bucket_count = len(metadata_only_changed_bucket_keys)
    representative_state_changed_bucket_count = len(representative_state_changed_bucket_keys)
    changed_field_profile = summarize_branch_selector_compatibility_target_contract_changed_field_profile(
        changed_field_counts
    )
    changed_bucket_transition_summaries = (
        render_branch_selector_compatibility_target_contract_changed_bucket_transition_summaries(
            changed_bucket_details
        )
    )
    changed_bucket_transition_summary_map = (
        summarize_branch_selector_compatibility_target_contract_changed_bucket_transition_summary_map(
            changed_bucket_details
        )
    )
    exact_changed_bucket_lines = render_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
        changed_bucket_transition_summary_map
    )
    focus_changed_bucket_transition_lines = (
        render_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
            changed_bucket_transition_summary_map,
            bucket_keys=COMPATIBILITY_TARGET_CONTINUITY_FOCUS_BUCKET_KEYS,
        )
    )
    change_review_summary = render_branch_selector_compatibility_target_contract_change_review_summary(
        changed_field_profile=changed_field_profile,
        changed_field_counts=changed_field_counts,
        changed_bucket_transition_summaries=changed_bucket_transition_summaries,
    )
    focus_change_review_summary = (
        render_branch_selector_compatibility_target_contract_focus_change_review_summary(
            changed_field_profile=changed_field_profile,
            changed_field_counts=changed_field_counts,
            focus_changed_bucket_transition_lines=focus_changed_bucket_transition_lines,
            exact_changed_bucket_lines=exact_changed_bucket_lines,
        )
    )
    bucket_membership_changed = bool(added_bucket_keys or removed_bucket_keys)
    all_changed_buckets_metadata_only = bool(changed_bucket_keys) and (
        metadata_only_changed_bucket_count == changed_bucket_count
    )
    any_representative_state_changed = bool(representative_state_changed_bucket_keys)

    if not previous_narrowing:
        status = "no_prior_contract"
        status_reason = "missing_prior_narrowing"
        summary = (
            "no prior compatibility-target narrowing report was supplied, so exact contract carry-forward is not checked yet"
        )
        next_action = (
            "pass the prior family-summary JSON on the next compatible refresh to verify whether the narrowed contract stayed identical"
        )
        exact_match = False
    elif not current_state_map_available or not previous_state_map_available:
        status = "no_prior_contract"
        status_reason = "missing_exact_state_map"
        summary = (
            "a prior narrowed contract was supplied, but one side is missing the exact bucket-contract state map, so contract_key alone is not enough to prove exact carry-forward"
        )
        next_action = (
            "rerun the compared family summaries with exact bucket-contract state labels before calling the narrowed contract carried forward"
        )
        exact_match = False
    elif missing_context_metadata_bucket_keys:
        status = "no_prior_contract"
        status_reason = "missing_context_metadata"
        summary = (
            "a prior narrowed contract was supplied, but one side is missing exact bucket-contract branch context for "
            f"{render_surface_list(missing_context_metadata_bucket_keys)}, so the carried contract cannot be treated as exact yet"
        )
        next_action = (
            "rerun the compared family summaries with exact branch-context metadata before calling the narrowed contract carried forward"
        )
        exact_match = False
    elif not added_bucket_keys and not removed_bucket_keys and not changed_bucket_keys:
        status = "carried_forward_exactly"
        status_reason = "exact_state_map_match"
        if current_contract_key and previous_contract_key and current_contract_key == previous_contract_key:
            summary = (
                "the narrowed compatibility-target contract matches the prior family summary exactly, so the frozen lane can carry it forward without reopening already-resolved buckets"
            )
        else:
            summary = (
                "the narrowed compatibility-target bucket contract still matches the prior family summary exactly even though one or both rendered contract keys were missing or changed"
            )
        next_action = (
            "keep the carried-forward contract fixed and resolve only the still-uncovered seam buckets before another runtime retarget"
        )
        exact_match = True
    else:
        changed_parts: list[str] = []
        if added_bucket_keys:
            changed_parts.append(f"added {render_surface_list(added_bucket_keys)}")
        if removed_bucket_keys:
            changed_parts.append(f"removed {render_surface_list(removed_bucket_keys)}")
        if changed_bucket_keys:
            changed_parts.append(f"changed {render_surface_list(changed_bucket_keys)}")
        change_summary = render_surface_list(changed_parts) if changed_parts else "the surfaced narrowed contract drifted"
        status = "contract_changed"
        status_reason = "bucket_contract_drift"
        metadata_only_change = all_changed_buckets_metadata_only and not bucket_membership_changed
        if metadata_only_change:
            changed_bucket_labels = render_surface_list(
                [detail.get("bucket_label", detail.get("bucket_key", "<none>")) for detail in changed_bucket_details]
            )
            changed_field_labels = render_branch_selector_compatibility_target_contract_changed_fields(
                sorted(changed_field_counts)
            )
            if changed_field_profile == "bundle_count_only":
                summary = (
                    "the narrowed compatibility-target contract kept the same representative state labels, "
                    f"but exact carried bundle counts drifted across {changed_bucket_labels}"
                )
            else:
                summary = (
                    "the narrowed compatibility-target contract kept the same representative state labels, "
                    f"but exact bucket metadata drifted across {changed_bucket_labels}: {changed_field_labels}"
                )
        elif representative_state_changed_bucket_keys:
            representative_bucket_labels = render_surface_list(
                [
                    detail.get("bucket_label", detail.get("bucket_key", "<none>"))
                    for detail in changed_bucket_details
                    if str(detail.get("bucket_key") or "") in representative_state_changed_bucket_keys
                ]
            )
            metadata_only_bucket_labels = render_surface_list(
                [
                    detail.get("bucket_label", detail.get("bucket_key", "<none>"))
                    for detail in changed_bucket_details
                    if str(detail.get("bucket_key") or "") in metadata_only_changed_bucket_keys
                ]
            )
            summary = (
                "the narrowed compatibility-target contract no longer matches the prior family summary exactly: "
                f"representative state changed across {representative_bucket_labels}"
            )
            if bucket_membership_changed:
                summary += f", and {change_summary}"
            elif metadata_only_changed_bucket_keys:
                summary += f", while exact bucket metadata also drifted across {metadata_only_bucket_labels}"
        else:
            summary = (
                "the narrowed compatibility-target contract no longer matches the prior family summary exactly: "
                f"{change_summary}"
            )
        if changed_bucket_transition_summaries:
            next_action = (
                "read the focused change review summary "
                f"({focus_change_review_summary if focus_change_review_summary != '<none>' else change_review_summary})"
                + " before carrying this narrower target forward or freezing it for OpenMem"
            )
        else:
            next_action = (
                "review the changed bucket contract directly before carrying this narrower target forward or freezing it for OpenMem"
            )
        exact_match = False

    contract_change_signal = summarize_branch_selector_compatibility_target_contract_change_signal(
        status=status,
        added_bucket_keys=added_bucket_keys,
        removed_bucket_keys=removed_bucket_keys,
        changed_bucket_keys=changed_bucket_keys,
        metadata_only_changed_bucket_keys=metadata_only_changed_bucket_keys,
        representative_state_changed_bucket_keys=representative_state_changed_bucket_keys,
    )
    change_classification_detail_complete = (
        summarize_branch_selector_compatibility_target_contract_change_classification_detail_complete(
            changed_bucket_details
        )
    )
    change_classification_source = (
        resolve_branch_selector_compatibility_target_contract_change_classification_source(
            changed_bucket_details=changed_bucket_details,
            stored_metadata_only_changed_bucket_keys=None,
            stored_representative_state_changed_bucket_keys=None,
        )
    )

    return {
        "status": status,
        "status_reason": status_reason,
        "exact_match": exact_match,
        "summary": summary,
        "next_action": next_action,
        "current_contract_key": current_contract_key,
        "previous_contract_key": previous_contract_key,
        "current_contract_status": current_narrowing.get("contract_status"),
        "previous_contract_status": previous_narrowing.get("contract_status"),
        "current_state_map_available": current_state_map_available,
        "previous_state_map_available": previous_state_map_available,
        "current_state_map_source": current_state_map_source,
        "previous_state_map_source": previous_state_map_source,
        "current_state_map": current_state_map,
        "previous_state_map": previous_state_map,
        "context_sensitive_bucket_keys": context_sensitive_bucket_keys,
        "current_context_metadata_complete": not current_missing_context_metadata_bucket_keys,
        "previous_context_metadata_complete": not previous_missing_context_metadata_bucket_keys,
        "current_missing_context_metadata_bucket_keys": current_missing_context_metadata_bucket_keys,
        "previous_missing_context_metadata_bucket_keys": previous_missing_context_metadata_bucket_keys,
        "missing_context_metadata_bucket_keys": missing_context_metadata_bucket_keys,
        "added_bucket_keys": added_bucket_keys,
        "removed_bucket_keys": removed_bucket_keys,
        "changed_bucket_keys": changed_bucket_keys,
        "changed_bucket_count": changed_bucket_count,
        "changed_field_counts": changed_field_counts,
        "changed_field_profile": changed_field_profile,
        "changed_bucket_transition_summaries": changed_bucket_transition_summaries,
        "changed_bucket_transition_summary_map": changed_bucket_transition_summary_map,
        "exact_changed_bucket_lines": exact_changed_bucket_lines,
        "focus_changed_bucket_transition_lines": focus_changed_bucket_transition_lines,
        "change_review_summary": change_review_summary,
        "focus_change_review_summary": focus_change_review_summary,
        "contract_change_signal": contract_change_signal,
        "change_classification_source": change_classification_source,
        "change_classification_detail_complete": change_classification_detail_complete,
        "bucket_membership_changed": bucket_membership_changed,
        "all_changed_buckets_metadata_only": all_changed_buckets_metadata_only,
        "metadata_only_changed_bucket_keys": metadata_only_changed_bucket_keys,
        "metadata_only_changed_bucket_count": metadata_only_changed_bucket_count,
        "representative_state_changed_bucket_keys": representative_state_changed_bucket_keys,
        "representative_state_changed_bucket_count": representative_state_changed_bucket_count,
        "any_representative_state_changed": any_representative_state_changed,
        "added_bucket_details": added_bucket_details,
        "removed_bucket_details": removed_bucket_details,
        "changed_bucket_details": changed_bucket_details,
        "unchanged_bucket_keys": unchanged_bucket_keys,
    }


def summarize_branch_selector_compatibility_target_freeze_gate(
    compatibility_target_narrowing: dict[str, Any] | None,
    compatibility_target_contract_continuity: dict[str, Any] | None,
) -> dict[str, Any]:
    compatibility_target_narrowing = compatibility_target_narrowing or {}
    compatibility_target_contract_continuity = compatibility_target_contract_continuity or {}

    freeze_ready = bool(compatibility_target_narrowing.get("freeze_ready"))
    contract_status = str(compatibility_target_narrowing.get("contract_status") or "<none>")
    continuity_status = str(compatibility_target_contract_continuity.get("status") or "<none>")
    current_contract_key = compatibility_target_narrowing.get("contract_key")
    previous_contract_key = compatibility_target_contract_continuity.get("previous_contract_key")
    continuity_reason = str(compatibility_target_contract_continuity.get("status_reason") or "<none>")
    context_sensitive_bucket_keys = [
        str(bucket_key)
        for bucket_key in (compatibility_target_contract_continuity.get("context_sensitive_bucket_keys") or [])
        if bucket_key is not None
    ]
    current_context_metadata_complete = bool(
        compatibility_target_contract_continuity.get("current_context_metadata_complete")
    )
    previous_context_metadata_complete = bool(
        compatibility_target_contract_continuity.get("previous_context_metadata_complete")
    )
    current_missing_context_metadata_bucket_keys = [
        str(bucket_key)
        for bucket_key in (
            compatibility_target_contract_continuity.get("current_missing_context_metadata_bucket_keys")
            or []
        )
        if bucket_key is not None
    ]
    previous_missing_context_metadata_bucket_keys = [
        str(bucket_key)
        for bucket_key in (
            compatibility_target_contract_continuity.get("previous_missing_context_metadata_bucket_keys")
            or []
        )
        if bucket_key is not None
    ]
    missing_context_metadata_bucket_keys = [
        str(bucket_key)
        for bucket_key in (
            compatibility_target_contract_continuity.get("missing_context_metadata_bucket_keys") or []
        )
        if bucket_key is not None
    ]
    changed_bucket_details = [
        detail
        for detail in (compatibility_target_contract_continuity.get("changed_bucket_details") or [])
        if isinstance(detail, dict)
    ]
    stored_exact_changed_bucket_lines = (
        compatibility_target_contract_continuity.get("exact_changed_bucket_lines")
    )
    changed_bucket_keys = resolve_branch_selector_compatibility_target_contract_changed_bucket_keys(
        stored_keys=compatibility_target_contract_continuity.get("changed_bucket_keys"),
        stored_lines=stored_exact_changed_bucket_lines,
        changed_bucket_details=changed_bucket_details,
    )
    changed_bucket_detail_coverage_complete = (
        summarize_branch_selector_compatibility_target_contract_changed_bucket_detail_coverage_complete(
            changed_bucket_keys,
            changed_bucket_details,
        )
    )
    metadata_only_changed_bucket_keys = (
        resolve_branch_selector_compatibility_target_contract_metadata_only_changed_bucket_keys(
            stored_keys=compatibility_target_contract_continuity.get(
                "metadata_only_changed_bucket_keys"
            ),
            changed_bucket_details=changed_bucket_details,
            prefer_stored_backfill=not changed_bucket_detail_coverage_complete,
        )
    )
    representative_state_changed_bucket_keys = (
        resolve_branch_selector_compatibility_target_contract_representative_state_changed_bucket_keys(
            stored_keys=compatibility_target_contract_continuity.get(
                "representative_state_changed_bucket_keys"
            ),
            changed_bucket_details=changed_bucket_details,
            prefer_stored_backfill=not changed_bucket_detail_coverage_complete,
        )
    )
    change_classification_detail_complete = (
        summarize_branch_selector_compatibility_target_contract_change_classification_detail_complete(
            changed_bucket_details
        )
    )
    change_classification_source = (
        resolve_branch_selector_compatibility_target_contract_change_classification_source(
            changed_bucket_details=changed_bucket_details,
            stored_metadata_only_changed_bucket_keys=compatibility_target_contract_continuity.get(
                "metadata_only_changed_bucket_keys"
            ),
            stored_representative_state_changed_bucket_keys=compatibility_target_contract_continuity.get(
                "representative_state_changed_bucket_keys"
            ),
        )
    )
    changed_bucket_count = resolve_branch_selector_compatibility_target_contract_bucket_count(
        stored_count=compatibility_target_contract_continuity.get("changed_bucket_count"),
        bucket_keys=changed_bucket_keys,
        prefer_recomputed_count=bool(changed_bucket_details),
    )
    metadata_only_changed_bucket_count = (
        resolve_branch_selector_compatibility_target_contract_bucket_count(
            stored_count=compatibility_target_contract_continuity.get(
                "metadata_only_changed_bucket_count"
            ),
            bucket_keys=metadata_only_changed_bucket_keys,
            prefer_recomputed_count=bool(changed_bucket_details),
        )
    )
    representative_state_changed_bucket_count = (
        resolve_branch_selector_compatibility_target_contract_bucket_count(
            stored_count=compatibility_target_contract_continuity.get(
                "representative_state_changed_bucket_count"
            ),
            bucket_keys=representative_state_changed_bucket_keys,
            prefer_recomputed_count=bool(changed_bucket_details),
        )
    )
    changed_field_counts = resolve_branch_selector_compatibility_target_contract_changed_field_counts(
        stored_counts=compatibility_target_contract_continuity.get("changed_field_counts"),
        changed_bucket_details=changed_bucket_details,
    )
    changed_field_profile = resolve_branch_selector_compatibility_target_contract_changed_field_profile(
        stored_profile=compatibility_target_contract_continuity.get("changed_field_profile"),
        changed_field_counts=changed_field_counts,
    )
    changed_bucket_transition_summary_map = (
        resolve_branch_selector_compatibility_target_contract_changed_bucket_transition_summary_map(
            stored_summary_map=compatibility_target_contract_continuity.get(
                "changed_bucket_transition_summary_map"
            ),
            changed_bucket_details=changed_bucket_details,
            bucket_keys=changed_bucket_keys,
        )
    )
    changed_bucket_transition_summaries = (
        resolve_branch_selector_compatibility_target_contract_changed_bucket_transition_summaries(
            stored_summaries=compatibility_target_contract_continuity.get(
                "changed_bucket_transition_summaries"
            ),
            changed_bucket_details=changed_bucket_details,
            changed_bucket_transition_summary_map=changed_bucket_transition_summary_map,
            bucket_keys=changed_bucket_keys,
        )
    )
    exact_changed_bucket_lines = resolve_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
        stored_lines=stored_exact_changed_bucket_lines,
        changed_bucket_transition_summary_map=changed_bucket_transition_summary_map,
        bucket_keys=changed_bucket_keys,
    )
    focus_changed_bucket_transition_lines = (
        resolve_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
            stored_lines=compatibility_target_contract_continuity.get(
                "focus_changed_bucket_transition_lines"
            ),
            changed_bucket_transition_summary_map=changed_bucket_transition_summary_map,
            bucket_keys=COMPATIBILITY_TARGET_CONTINUITY_FOCUS_BUCKET_KEYS,
        )
    )
    change_review_summary = resolve_branch_selector_compatibility_target_contract_change_review_summary(
        stored_summary=compatibility_target_contract_continuity.get("change_review_summary"),
        changed_field_profile=changed_field_profile,
        changed_field_counts=changed_field_counts,
        changed_bucket_transition_summaries=changed_bucket_transition_summaries,
    )
    focus_change_review_summary = resolve_branch_selector_compatibility_target_contract_focus_change_review_summary(
        stored_summary=compatibility_target_contract_continuity.get("focus_change_review_summary"),
        changed_field_profile=changed_field_profile,
        changed_field_counts=changed_field_counts,
        focus_changed_bucket_transition_lines=focus_changed_bucket_transition_lines,
        exact_changed_bucket_lines=exact_changed_bucket_lines,
    )
    added_bucket_details = [
        detail
        for detail in (compatibility_target_contract_continuity.get("added_bucket_details") or [])
        if isinstance(detail, dict)
    ]
    added_bucket_keys = resolve_branch_selector_compatibility_target_contract_bucket_keys(
        stored_keys=compatibility_target_contract_continuity.get("added_bucket_keys"),
        bucket_details=added_bucket_details,
    )
    removed_bucket_details = [
        detail
        for detail in (compatibility_target_contract_continuity.get("removed_bucket_details") or [])
        if isinstance(detail, dict)
    ]
    removed_bucket_keys = resolve_branch_selector_compatibility_target_contract_bucket_keys(
        stored_keys=compatibility_target_contract_continuity.get("removed_bucket_keys"),
        bucket_details=removed_bucket_details,
    )
    if continuity_status == "contract_changed":
        contract_change_signal = summarize_branch_selector_compatibility_target_contract_change_signal(
            status=continuity_status,
            added_bucket_keys=added_bucket_keys,
            removed_bucket_keys=removed_bucket_keys,
            changed_bucket_keys=changed_bucket_keys,
            metadata_only_changed_bucket_keys=metadata_only_changed_bucket_keys,
            representative_state_changed_bucket_keys=representative_state_changed_bucket_keys,
        )
    else:
        contract_change_signal = str(
            compatibility_target_contract_continuity.get("contract_change_signal") or "<none>"
        )

    if contract_status == "not_needed":
        status = "not_needed"
        allow_freeze = False
        review_as_fresh_contract = False
        summary = (
            "no narrower compatibility-target freeze is needed because the checked family does not currently expose an open bucket contract to carry"
        )
        next_action = compatibility_target_narrowing.get("next_action") or "review the surviving mismatch directly"
    elif not freeze_ready:
        status = "blocked_on_bucket_resolution"
        allow_freeze = False
        review_as_fresh_contract = False
        summary = (
            "freeze-ready remains blocked because at least one open seam bucket still lacks a stable/dominant representative state"
        )
        next_action = (
            compatibility_target_narrowing.get("contract_next_action")
            or compatibility_target_narrowing.get("next_action")
            or "resolve the remaining open seam buckets before freezing the narrower target"
        )
    elif continuity_status == "carried_forward_exactly":
        status = "ready_to_freeze"
        allow_freeze = True
        review_as_fresh_contract = False
        summary = (
            "freeze-ready is backed by exact contract continuity, so this narrower compatibility target can be frozen without treating freeze_ready alone as proof"
        )
        next_action = (
            "freeze the carried-forward narrowed target if OpenMem needs this sibling qmd family before any runtime retarget"
        )
    elif continuity_status == "contract_changed":
        status = "blocked_on_contract_change"
        allow_freeze = False
        review_as_fresh_contract = True
        if contract_change_signal == "metadata_only":
            if changed_field_profile == "bundle_count_only":
                summary = (
                    "freeze-ready is not enough by itself because the narrowed contract's carried bundle counts changed against the prior family summary"
                )
            else:
                summary = (
                    "freeze-ready is not enough by itself because the narrowed contract's exact bucket metadata changed against the prior family summary"
                )
        elif contract_change_signal == "bucket_membership_changed":
            summary = (
                "freeze-ready is not enough by itself because the narrowed contract added or removed carried buckets against the prior family summary"
            )
        elif contract_change_signal in {"representative_state_changed", "representative_and_metadata_changed"}:
            summary = (
                "freeze-ready is not enough by itself because the narrowed contract's representative bucket state changed against the prior family summary"
            )
        else:
            summary = (
                "freeze-ready is not enough by itself because the narrowed contract changed against the prior family summary"
            )
        next_action = (
            compatibility_target_contract_continuity.get("next_action")
            or "review the changed bucket contract as a fresh narrowed target before freezing it"
        )
    else:
        status = "blocked_on_continuity"
        allow_freeze = False
        review_as_fresh_contract = True
        summary = (
            "freeze-ready is not enough by itself because exact narrowed-contract continuity has not been proven against a prior family summary"
        )
        next_action = (
            compatibility_target_contract_continuity.get("next_action")
            or "recheck exact narrowed-contract continuity before freezing this target"
        )

    return {
        "status": status,
        "allow_freeze": allow_freeze,
        "review_as_fresh_contract": review_as_fresh_contract,
        "summary": summary,
        "next_action": next_action,
        "freeze_ready": freeze_ready,
        "contract_status": contract_status,
        "continuity_status": continuity_status,
        "continuity_reason": continuity_reason,
        "context_sensitive_bucket_keys": context_sensitive_bucket_keys,
        "current_context_metadata_complete": current_context_metadata_complete,
        "previous_context_metadata_complete": previous_context_metadata_complete,
        "current_missing_context_metadata_bucket_keys": current_missing_context_metadata_bucket_keys,
        "previous_missing_context_metadata_bucket_keys": previous_missing_context_metadata_bucket_keys,
        "missing_context_metadata_bucket_keys": missing_context_metadata_bucket_keys,
        "contract_change_signal": contract_change_signal,
        "change_classification_source": change_classification_source,
        "change_classification_detail_complete": change_classification_detail_complete,
        "changed_bucket_keys": changed_bucket_keys,
        "changed_bucket_details": changed_bucket_details,
        "changed_bucket_transition_summaries": changed_bucket_transition_summaries,
        "changed_bucket_transition_summary_map": changed_bucket_transition_summary_map,
        "exact_changed_bucket_lines": exact_changed_bucket_lines,
        "focus_changed_bucket_transition_lines": focus_changed_bucket_transition_lines,
        "added_bucket_keys": added_bucket_keys,
        "added_bucket_details": added_bucket_details,
        "removed_bucket_keys": removed_bucket_keys,
        "removed_bucket_details": removed_bucket_details,
        "metadata_only_changed_bucket_keys": metadata_only_changed_bucket_keys,
        "representative_state_changed_bucket_keys": representative_state_changed_bucket_keys,
        "changed_bucket_count": changed_bucket_count,
        "metadata_only_changed_bucket_count": metadata_only_changed_bucket_count,
        "representative_state_changed_bucket_count": representative_state_changed_bucket_count,
        "changed_field_counts": changed_field_counts,
        "changed_field_profile": changed_field_profile,
        "change_review_summary": change_review_summary,
        "focus_change_review_summary": focus_change_review_summary,
        "current_contract_key": current_contract_key,
        "previous_contract_key": previous_contract_key,
        "current_state_map_available": bool(
            compatibility_target_contract_continuity.get("current_state_map_available")
        ),
        "previous_state_map_available": bool(
            compatibility_target_contract_continuity.get("previous_state_map_available")
        ),
        "current_state_map_source": compatibility_target_contract_continuity.get(
            "current_state_map_source"
        ),
        "previous_state_map_source": compatibility_target_contract_continuity.get(
            "previous_state_map_source"
        ),
    }


def summarize_branch_selector_freeze_vs_runtime_decision(
    runtime_retarget_gate: dict[str, Any] | None,
    compatibility_target_narrowing: dict[str, Any] | None,
    compatibility_target_freeze_gate: dict[str, Any] | None,
) -> dict[str, Any]:
    runtime_retarget_gate = runtime_retarget_gate or {}
    compatibility_target_narrowing = compatibility_target_narrowing or {}
    compatibility_target_freeze_gate = compatibility_target_freeze_gate or {}

    allow_runtime_retarget = bool(runtime_retarget_gate.get("allow_runtime_retarget"))
    allow_freeze = bool(compatibility_target_freeze_gate.get("allow_freeze"))
    freeze_ready = bool(compatibility_target_narrowing.get("freeze_ready"))
    contract_status = str(compatibility_target_narrowing.get("contract_status") or "<none>")
    current_contract_key = compatibility_target_freeze_gate.get("current_contract_key")
    previous_contract_key = compatibility_target_freeze_gate.get("previous_contract_key")
    runtime_retarget_status = str(runtime_retarget_gate.get("status") or "<none>")
    freeze_gate_status = str(compatibility_target_freeze_gate.get("status") or "<none>")
    continuity_status = str(compatibility_target_freeze_gate.get("continuity_status") or "<none>")
    continuity_reason = str(compatibility_target_freeze_gate.get("continuity_reason") or "<none>")
    context_sensitive_bucket_keys = [
        str(bucket_key)
        for bucket_key in (compatibility_target_freeze_gate.get("context_sensitive_bucket_keys") or [])
        if bucket_key is not None
    ]
    current_context_metadata_complete = bool(
        compatibility_target_freeze_gate.get("current_context_metadata_complete")
    )
    previous_context_metadata_complete = bool(
        compatibility_target_freeze_gate.get("previous_context_metadata_complete")
    )
    current_missing_context_metadata_bucket_keys = [
        str(bucket_key)
        for bucket_key in (
            compatibility_target_freeze_gate.get("current_missing_context_metadata_bucket_keys") or []
        )
        if bucket_key is not None
    ]
    previous_missing_context_metadata_bucket_keys = [
        str(bucket_key)
        for bucket_key in (
            compatibility_target_freeze_gate.get("previous_missing_context_metadata_bucket_keys") or []
        )
        if bucket_key is not None
    ]
    missing_context_metadata_bucket_keys = [
        str(bucket_key)
        for bucket_key in (
            compatibility_target_freeze_gate.get("missing_context_metadata_bucket_keys") or []
        )
        if bucket_key is not None
    ]
    current_state_map_available = bool(
        compatibility_target_freeze_gate.get("current_state_map_available")
    )
    previous_state_map_available = bool(
        compatibility_target_freeze_gate.get("previous_state_map_available")
    )
    current_state_map_source = str(
        compatibility_target_freeze_gate.get("current_state_map_source") or "<none>"
    )
    previous_state_map_source = str(
        compatibility_target_freeze_gate.get("previous_state_map_source") or "<none>"
    )
    contract_change_signal = str(
        compatibility_target_freeze_gate.get("contract_change_signal") or "<none>"
    )
    review_as_fresh_contract = bool(
        compatibility_target_freeze_gate.get("review_as_fresh_contract")
    )
    family_classification = str(runtime_retarget_gate.get("family_classification") or "<none>")
    required_condition = str(runtime_retarget_gate.get("required_condition") or "<none>")
    blocking_bucket_keys = [
        str(bucket_key)
        for bucket_key in (runtime_retarget_gate.get("blocking_bucket_keys") or [])
        if bucket_key is not None
    ]
    blocking_bucket_labels = [
        str(label)
        for label in (runtime_retarget_gate.get("blocking_bucket_labels") or [])
        if label is not None
    ]
    blocking_bucket_details = normalize_runtime_blocking_bucket_details(
        runtime_retarget_gate.get("blocking_bucket_details") or []
    )
    blocking_bucket_review_lines = render_runtime_blocking_bucket_review_lines(
        blocking_bucket_details,
        bucket_keys=blocking_bucket_keys,
    )
    open_bucket_count = int(compatibility_target_narrowing.get("open_bucket_count") or 0)
    ready_bucket_count = int(compatibility_target_narrowing.get("ready_bucket_count") or 0)
    candidate_bucket_labels = [
        str(label)
        for label in (compatibility_target_narrowing.get("candidate_bucket_labels") or [])
        if label is not None
    ]
    unresolved_bucket_labels = [
        str(label)
        for label in (compatibility_target_narrowing.get("unresolved_bucket_labels") or [])
        if label is not None
    ]
    changed_bucket_keys = [
        str(bucket_key)
        for bucket_key in (compatibility_target_freeze_gate.get("changed_bucket_keys") or [])
        if bucket_key is not None
    ]
    runtime_blocking_changed_bucket_keys = summarize_compatibility_target_bucket_key_overlap(
        changed_bucket_keys,
        blocking_bucket_keys,
    )
    runtime_blocking_changed_bucket_labels = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in runtime_blocking_changed_bucket_keys
    ]
    freeze_only_changed_bucket_keys = summarize_compatibility_target_bucket_key_difference(
        changed_bucket_keys,
        runtime_blocking_changed_bucket_keys,
    )
    freeze_only_changed_bucket_labels = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in freeze_only_changed_bucket_keys
    ]
    runtime_only_blocking_bucket_keys = summarize_compatibility_target_bucket_key_difference(
        blocking_bucket_keys,
        runtime_blocking_changed_bucket_keys,
    )
    runtime_only_blocking_bucket_labels = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in runtime_only_blocking_bucket_keys
    ]
    runtime_blocking_changed_bucket_review_lines = render_runtime_blocking_bucket_review_lines(
        blocking_bucket_details,
        bucket_keys=runtime_blocking_changed_bucket_keys,
    )
    runtime_only_blocking_bucket_review_lines = render_runtime_blocking_bucket_review_lines(
        blocking_bucket_details,
        bucket_keys=runtime_only_blocking_bucket_keys,
    )
    bucket_candidate_details = normalize_branch_selector_compatibility_target_bucket_candidate_details(
        compatibility_target_narrowing.get("bucket_candidates") or []
    )
    bucket_candidate_detail_by_key = {
        str(detail.get("bucket_key") or ""): detail for detail in bucket_candidate_details
    }
    runtime_only_blocking_bucket_keys_with_candidate_status = (
        summarize_compatibility_target_bucket_key_overlap(
            runtime_only_blocking_bucket_keys,
            bucket_candidate_detail_by_key,
        )
    )
    runtime_only_blocking_missing_candidate_bucket_keys = (
        summarize_compatibility_target_bucket_key_difference(
            runtime_only_blocking_bucket_keys,
            runtime_only_blocking_bucket_keys_with_candidate_status,
        )
    )
    runtime_only_blocking_missing_candidate_bucket_labels = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in runtime_only_blocking_missing_candidate_bucket_keys
    ]
    runtime_only_blocking_missing_candidate_bucket_review_lines = (
        render_runtime_only_missing_candidate_bucket_review_lines(
            runtime_only_blocking_missing_candidate_bucket_keys
        )
    )
    runtime_only_blocking_bucket_coverage_lines = (
        render_runtime_only_blocking_bucket_coverage_lines(
            runtime_only_blocking_bucket_keys,
            bucket_candidate_details,
        )
    )
    runtime_only_blocking_ready_bucket_keys = [
        bucket_key
        for bucket_key in runtime_only_blocking_bucket_keys_with_candidate_status
        if str(
            (bucket_candidate_detail_by_key.get(bucket_key) or {}).get("status") or "<none>"
        )
        in COMPATIBILITY_TARGET_READY_CANDIDATE_STATUSES
    ]
    runtime_only_blocking_ready_bucket_labels = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in runtime_only_blocking_ready_bucket_keys
    ]
    runtime_only_blocking_ready_bucket_review_lines = (
        render_branch_selector_compatibility_target_bucket_candidate_review_lines(
            bucket_candidate_details,
            bucket_keys=runtime_only_blocking_ready_bucket_keys,
        )
    )
    runtime_only_blocking_unresolved_bucket_keys = summarize_compatibility_target_bucket_key_difference(
        runtime_only_blocking_bucket_keys_with_candidate_status,
        runtime_only_blocking_ready_bucket_keys,
    )
    runtime_only_blocking_unresolved_bucket_labels = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in runtime_only_blocking_unresolved_bucket_keys
    ]
    runtime_only_blocking_unresolved_bucket_review_lines = (
        render_branch_selector_compatibility_target_bucket_candidate_review_lines(
            bucket_candidate_details,
            bucket_keys=runtime_only_blocking_unresolved_bucket_keys,
        )
    )
    runtime_only_blocking_ready_bucket_next_actions = (
        summarize_branch_selector_compatibility_target_bucket_candidate_next_actions(
            bucket_candidate_details,
            bucket_keys=runtime_only_blocking_ready_bucket_keys,
        )
    )
    runtime_only_blocking_unresolved_bucket_next_actions = (
        summarize_branch_selector_compatibility_target_bucket_candidate_next_actions(
            bucket_candidate_details,
            bucket_keys=runtime_only_blocking_unresolved_bucket_keys,
        )
    )
    runtime_only_blocking_missing_candidate_bucket_next_actions = (
        render_runtime_only_missing_candidate_bucket_next_actions(
            runtime_only_blocking_missing_candidate_bucket_keys
        )
    )
    changed_bucket_count = len(changed_bucket_keys)
    runtime_blocking_changed_bucket_count = len(runtime_blocking_changed_bucket_keys)
    freeze_only_changed_bucket_count = len(freeze_only_changed_bucket_keys)
    runtime_only_blocking_bucket_count = len(runtime_only_blocking_bucket_keys)
    runtime_only_blocking_ready_bucket_count = len(runtime_only_blocking_ready_bucket_keys)
    runtime_only_blocking_unresolved_bucket_count = len(runtime_only_blocking_unresolved_bucket_keys)
    runtime_only_blocking_missing_candidate_bucket_count = len(
        runtime_only_blocking_missing_candidate_bucket_keys
    )
    if not runtime_only_blocking_bucket_keys:
        runtime_only_blocking_candidate_coverage_status = "no_runtime_only_blockers"
        runtime_only_blocking_candidate_coverage_summary = (
            "no runtime-only seam blockers sit outside the carried drift"
        )
    elif not bucket_candidate_details:
        runtime_only_blocking_candidate_coverage_status = "candidate_status_unavailable"
        runtime_only_blocking_candidate_coverage_summary = (
            "runtime-only seam blockers exist, but this report does not carry narrowed-candidate status for them yet"
        )
    elif runtime_only_blocking_missing_candidate_bucket_count == 0:
        runtime_only_blocking_candidate_coverage_status = "complete"
        runtime_only_blocking_candidate_coverage_summary = (
            "every runtime-only seam blocker outside the carried drift has narrowed-candidate coverage in this report"
        )
    elif runtime_only_blocking_missing_candidate_bucket_count == runtime_only_blocking_bucket_count:
        runtime_only_blocking_candidate_coverage_status = "none_covered"
        runtime_only_blocking_candidate_coverage_summary = (
            "runtime-only seam blockers exist outside the carried drift, but none of them carries narrowed-candidate coverage in this report yet"
        )
    else:
        runtime_only_blocking_candidate_coverage_status = "incomplete"
        runtime_only_blocking_candidate_coverage_summary = (
            "some runtime-only seam blockers outside the carried drift still lack narrowed-candidate coverage in this report"
        )
    if not runtime_only_blocking_bucket_keys:
        runtime_only_blocking_narrowing_status = "no_runtime_only_blockers"
        runtime_only_blocking_narrowing_summary = (
            "no runtime-only seam blockers sit outside the carried contract drift"
        )
        runtime_only_blocking_next_action = (
            "no separate runtime-only narrowing move is needed outside the carried contract drift"
        )
    elif not bucket_candidate_details:
        runtime_only_blocking_narrowing_status = "candidate_status_unavailable"
        runtime_only_blocking_narrowing_summary = (
            "runtime-only seam blockers exist, but this report does not carry narrowed-candidate status for them yet"
        )
        runtime_only_blocking_next_action = (
            "refresh narrowed-candidate status for the runtime-only seam blockers on the next family report"
        )
    elif runtime_only_blocking_missing_candidate_bucket_count == runtime_only_blocking_bucket_count:
        runtime_only_blocking_narrowing_status = "runtime_only_blockers_missing_candidate_status"
        runtime_only_blocking_narrowing_summary = (
            "runtime-only seam blockers exist outside the carried drift, but none of them carries narrowed-candidate coverage in this report yet"
        )
        runtime_only_blocking_next_action = render_surface_list(
            runtime_only_blocking_missing_candidate_bucket_next_actions
        )
    elif runtime_only_blocking_ready_bucket_count == runtime_only_blocking_bucket_count:
        runtime_only_blocking_narrowing_status = "all_runtime_only_blockers_ready"
        runtime_only_blocking_narrowing_summary = (
            "every runtime-only seam blocker outside the carried drift already has a stable or dominant narrowed-target representative"
        )
        runtime_only_blocking_next_action = (
            "runtime-only blockers already have narrowed-target representatives, so focus next review on carried drift or the surviving family mismatch instead"
        )
    elif runtime_only_blocking_missing_candidate_bucket_count > 0:
        runtime_only_blocking_narrowing_status = "runtime_only_blockers_incomplete_candidate_coverage"
        if runtime_only_blocking_ready_bucket_count > 0 and runtime_only_blocking_unresolved_bucket_count > 0:
            runtime_only_blocking_narrowing_summary = (
                "some runtime-only seam blockers outside the carried drift already have narrowed-target representatives, some still need more review, and some still lack narrowed-candidate coverage in this report"
            )
        elif runtime_only_blocking_ready_bucket_count > 0:
            runtime_only_blocking_narrowing_summary = (
                "some runtime-only seam blockers outside the carried drift already have narrowed-target representatives, while others still lack narrowed-candidate coverage in this report"
            )
        elif runtime_only_blocking_unresolved_bucket_count > 0:
            runtime_only_blocking_narrowing_summary = (
                "some runtime-only seam blockers outside the carried drift still need more narrowed-target review, while others still lack narrowed-candidate coverage in this report"
            )
        else:
            runtime_only_blocking_narrowing_summary = (
                "runtime-only seam blockers outside the carried drift still lack narrowed-candidate coverage in this report"
            )
        runtime_only_blocking_next_action_lines = list(
            dict.fromkeys(
                runtime_only_blocking_missing_candidate_bucket_next_actions
                + runtime_only_blocking_unresolved_bucket_next_actions
            )
        )
        runtime_only_blocking_next_action = (
            render_surface_list(runtime_only_blocking_next_action_lines)
            if runtime_only_blocking_next_action_lines
            else "refresh or complete narrowed-candidate coverage for the runtime-only seam blockers before narrowing this family"
        )
    elif runtime_only_blocking_ready_bucket_count == 0:
        runtime_only_blocking_narrowing_status = "runtime_only_blockers_unresolved"
        runtime_only_blocking_narrowing_summary = (
            "every runtime-only seam blocker outside the carried drift still needs more narrowed-target review"
        )
        runtime_only_blocking_next_action = (
            render_surface_list(runtime_only_blocking_unresolved_bucket_next_actions)
            if runtime_only_blocking_unresolved_bucket_next_actions
            else "resolve the runtime-only seam blockers directly before narrowing this family"
        )
    else:
        runtime_only_blocking_narrowing_status = "runtime_only_blockers_mixed_readiness"
        runtime_only_blocking_narrowing_summary = (
            "some runtime-only seam blockers outside the carried drift already have narrowed-target representatives, while others still need more review"
        )
        runtime_only_blocking_next_action = (
            render_surface_list(runtime_only_blocking_unresolved_bucket_next_actions)
            if runtime_only_blocking_unresolved_bucket_next_actions
            else "finish the unresolved runtime-only seam blockers before treating the runtime-only lane as fully narrowed"
        )
    if changed_bucket_count == 0 and not blocking_bucket_keys:
        changed_runtime_overlap_status = "no_changed_or_runtime_blocking_buckets"
        changed_runtime_overlap_summary = (
            "the carried contract does not drift and the checked family does not currently report runtime-blocking seam buckets"
        )
    elif changed_bucket_count == 0:
        changed_runtime_overlap_status = "runtime_only"
        changed_runtime_overlap_summary = (
            "the carried contract does not drift, and every remaining blocker belongs only to runtime retarget review"
        )
    elif not blocking_bucket_keys:
        changed_runtime_overlap_status = "freeze_only"
        changed_runtime_overlap_summary = (
            "the carried contract drifts, but none of that drift is currently blocking runtime retarget"
        )
    elif runtime_blocking_changed_bucket_count == 0:
        changed_runtime_overlap_status = "disjoint"
        changed_runtime_overlap_summary = (
            "the carried contract drift is fully separate from the seam buckets still blocking runtime retarget"
        )
    elif (
        runtime_blocking_changed_bucket_count == changed_bucket_count
        and runtime_only_blocking_bucket_count == 0
    ):
        changed_runtime_overlap_status = "identical"
        changed_runtime_overlap_summary = (
            "every carried drift bucket is still one of the seam buckets blocking runtime retarget"
        )
    else:
        changed_runtime_overlap_status = "partial_overlap"
        changed_runtime_overlap_summary = (
            "some carried drift buckets still block runtime retarget, while others belong only to freeze review or only to runtime review"
        )
    metadata_only_changed_bucket_keys = [
        str(bucket_key)
        for bucket_key in (
            compatibility_target_freeze_gate.get("metadata_only_changed_bucket_keys") or []
        )
        if bucket_key is not None
    ]
    representative_state_changed_bucket_keys = [
        str(bucket_key)
        for bucket_key in (
            compatibility_target_freeze_gate.get("representative_state_changed_bucket_keys")
            or []
        )
        if bucket_key is not None
    ]
    changed_field_counts = dict(
        compatibility_target_freeze_gate.get("changed_field_counts") or {}
    )
    changed_field_profile = str(
        compatibility_target_freeze_gate.get("changed_field_profile") or "<none>"
    )
    change_classification_source = str(
        compatibility_target_freeze_gate.get("change_classification_source") or "<none>"
    )
    change_classification_detail_complete = bool(
        compatibility_target_freeze_gate.get("change_classification_detail_complete")
    )
    change_review_summary = str(
        compatibility_target_freeze_gate.get("change_review_summary") or ""
    )
    changed_bucket_transition_summaries = [
        str(summary)
        for summary in (compatibility_target_freeze_gate.get("changed_bucket_transition_summaries") or [])
        if str(summary)
    ]
    exact_changed_bucket_lines = [
        str(line)
        for line in (compatibility_target_freeze_gate.get("exact_changed_bucket_lines") or [])
        if str(line)
    ]
    focus_changed_bucket_transition_lines = [
        str(line)
        for line in (
            compatibility_target_freeze_gate.get("focus_changed_bucket_transition_lines") or []
        )
        if str(line)
    ]
    focus_change_review_summary = str(
        compatibility_target_freeze_gate.get("focus_change_review_summary") or ""
    )

    if allow_runtime_retarget:
        status = "runtime_retarget_ready"
        summary = (
            "the checked family is stable enough for direct persistent-mismatch runtime review, so no narrower compatibility-target freeze decision needs to come first"
        )
        next_action = (
            runtime_retarget_gate.get("next_action")
            or "review the surviving persistent mismatch directly instead of freezing a narrower sibling family first"
        )
    elif allow_freeze:
        status = "freeze_narrower_target_runtime_blocked"
        summary = (
            "the narrowed compatibility target carries forward exactly and can be frozen if needed, but sibling branch fanout still blocks any smart-query runtime retarget"
        )
        next_action = (
            "freeze the carried-forward narrowed target only if OpenMem needs this sibling qmd family; otherwise keep smart-query runtime fixed until one mismatch survives across the checked qmd family"
        )
    elif freeze_ready:
        status = "freeze_candidate_runtime_blocked"
        if freeze_gate_status == "blocked_on_contract_change":
            summary = (
                "the family already has a freeze-ready narrower target candidate, but carried contract drift still blocks freezing it and sibling branch fanout still blocks runtime retarget"
            )
        elif freeze_gate_status == "blocked_on_continuity":
            summary = (
                "the family already has a freeze-ready narrower target candidate, but exact continuity proof still blocks freezing it and sibling branch fanout still blocks runtime retarget"
            )
        else:
            summary = (
                "the family already has a freeze-ready narrower target candidate, but freezing it is still blocked and sibling branch fanout still blocks runtime retarget"
            )
        next_action = (
            compatibility_target_freeze_gate.get("next_action")
            or compatibility_target_narrowing.get("contract_next_action")
            or "finish narrowed-target review before freezing it, and keep runtime fixed until one mismatch survives across siblings"
        )
    elif contract_status == "partial_contract":
        status = "partial_target_runtime_blocked"
        summary = (
            "part of the narrower compatibility target is already explicit, but unresolved seam buckets still block freezing it and sibling branch fanout still blocks runtime retarget"
        )
        next_action = (
            compatibility_target_narrowing.get("contract_next_action")
            or compatibility_target_narrowing.get("next_action")
            or "carry the partial narrowed target forward and resolve the remaining seam buckets before freezing or retargeting anything"
        )
    else:
        status = "runtime_blocked_waiting_on_narrowing"
        summary = (
            "runtime retarget stays blocked by sibling branch fanout, and no freezeable narrower compatibility target is ready yet"
        )
        next_action = (
            compatibility_target_narrowing.get("next_action")
            or runtime_retarget_gate.get("required_condition")
            or "wait for a clearer sibling-family contract before freezing a narrower target or retargeting runtime"
        )

    return {
        "status": status,
        "summary": summary,
        "next_action": next_action,
        "allow_runtime_retarget": allow_runtime_retarget,
        "allow_freeze": allow_freeze,
        "freeze_ready": freeze_ready,
        "contract_status": contract_status,
        "current_contract_key": current_contract_key,
        "previous_contract_key": previous_contract_key,
        "runtime_retarget_status": runtime_retarget_status,
        "freeze_gate_status": freeze_gate_status,
        "family_classification": family_classification,
        "required_condition": required_condition,
        "blocking_bucket_keys": blocking_bucket_keys,
        "open_bucket_count": open_bucket_count,
        "ready_bucket_count": ready_bucket_count,
        "candidate_bucket_labels": candidate_bucket_labels,
        "unresolved_bucket_labels": unresolved_bucket_labels,
        "bucket_candidates": bucket_candidate_details,
        "continuity_status": continuity_status,
        "continuity_reason": continuity_reason,
        "context_sensitive_bucket_keys": context_sensitive_bucket_keys,
        "current_context_metadata_complete": current_context_metadata_complete,
        "previous_context_metadata_complete": previous_context_metadata_complete,
        "current_missing_context_metadata_bucket_keys": current_missing_context_metadata_bucket_keys,
        "previous_missing_context_metadata_bucket_keys": previous_missing_context_metadata_bucket_keys,
        "missing_context_metadata_bucket_keys": missing_context_metadata_bucket_keys,
        "current_state_map_available": current_state_map_available,
        "previous_state_map_available": previous_state_map_available,
        "current_state_map_source": current_state_map_source,
        "previous_state_map_source": previous_state_map_source,
        "contract_change_signal": contract_change_signal,
        "review_as_fresh_contract": review_as_fresh_contract,
        "blocking_bucket_labels": blocking_bucket_labels,
        "blocking_bucket_details": blocking_bucket_details,
        "blocking_bucket_review_lines": blocking_bucket_review_lines,
        "changed_bucket_keys": changed_bucket_keys,
        "changed_bucket_count": changed_bucket_count,
        "runtime_blocking_changed_bucket_keys": runtime_blocking_changed_bucket_keys,
        "runtime_blocking_changed_bucket_labels": runtime_blocking_changed_bucket_labels,
        "runtime_blocking_changed_bucket_review_lines": runtime_blocking_changed_bucket_review_lines,
        "runtime_blocking_changed_bucket_count": runtime_blocking_changed_bucket_count,
        "freeze_only_changed_bucket_keys": freeze_only_changed_bucket_keys,
        "freeze_only_changed_bucket_labels": freeze_only_changed_bucket_labels,
        "freeze_only_changed_bucket_count": freeze_only_changed_bucket_count,
        "runtime_only_blocking_bucket_keys": runtime_only_blocking_bucket_keys,
        "runtime_only_blocking_bucket_labels": runtime_only_blocking_bucket_labels,
        "runtime_only_blocking_bucket_review_lines": runtime_only_blocking_bucket_review_lines,
        "runtime_only_blocking_bucket_count": runtime_only_blocking_bucket_count,
        "runtime_only_blocking_candidate_coverage_status": runtime_only_blocking_candidate_coverage_status,
        "runtime_only_blocking_candidate_coverage_summary": runtime_only_blocking_candidate_coverage_summary,
        "runtime_only_blocking_narrowing_status": runtime_only_blocking_narrowing_status,
        "runtime_only_blocking_narrowing_summary": runtime_only_blocking_narrowing_summary,
        "runtime_only_blocking_ready_bucket_keys": runtime_only_blocking_ready_bucket_keys,
        "runtime_only_blocking_ready_bucket_labels": runtime_only_blocking_ready_bucket_labels,
        "runtime_only_blocking_ready_bucket_review_lines": runtime_only_blocking_ready_bucket_review_lines,
        "runtime_only_blocking_ready_bucket_next_actions": runtime_only_blocking_ready_bucket_next_actions,
        "runtime_only_blocking_ready_bucket_count": runtime_only_blocking_ready_bucket_count,
        "runtime_only_blocking_unresolved_bucket_keys": runtime_only_blocking_unresolved_bucket_keys,
        "runtime_only_blocking_unresolved_bucket_labels": runtime_only_blocking_unresolved_bucket_labels,
        "runtime_only_blocking_unresolved_bucket_review_lines": runtime_only_blocking_unresolved_bucket_review_lines,
        "runtime_only_blocking_unresolved_bucket_next_actions": runtime_only_blocking_unresolved_bucket_next_actions,
        "runtime_only_blocking_unresolved_bucket_count": runtime_only_blocking_unresolved_bucket_count,
        "runtime_only_blocking_missing_candidate_bucket_keys": runtime_only_blocking_missing_candidate_bucket_keys,
        "runtime_only_blocking_missing_candidate_bucket_labels": runtime_only_blocking_missing_candidate_bucket_labels,
        "runtime_only_blocking_bucket_coverage_lines": runtime_only_blocking_bucket_coverage_lines,
        "runtime_only_blocking_missing_candidate_bucket_review_lines": runtime_only_blocking_missing_candidate_bucket_review_lines,
        "runtime_only_blocking_missing_candidate_bucket_next_actions": runtime_only_blocking_missing_candidate_bucket_next_actions,
        "runtime_only_blocking_missing_candidate_bucket_count": runtime_only_blocking_missing_candidate_bucket_count,
        "runtime_only_blocking_next_action": runtime_only_blocking_next_action,
        "changed_runtime_overlap_status": changed_runtime_overlap_status,
        "changed_runtime_overlap_summary": changed_runtime_overlap_summary,
        "metadata_only_changed_bucket_keys": metadata_only_changed_bucket_keys,
        "representative_state_changed_bucket_keys": representative_state_changed_bucket_keys,
        "changed_field_counts": changed_field_counts,
        "changed_field_profile": changed_field_profile,
        "change_classification_source": change_classification_source,
        "change_classification_detail_complete": change_classification_detail_complete,
        "change_review_summary": change_review_summary,
        "changed_bucket_transition_summaries": changed_bucket_transition_summaries,
        "exact_changed_bucket_lines": exact_changed_bucket_lines,
        "focus_changed_bucket_transition_lines": focus_changed_bucket_transition_lines,
        "focus_change_review_summary": focus_change_review_summary,
    }


def summarize_split_sequence_against_maintained_runs(
    split_value: list[str],
    maintained_runs: list[dict[str, Any]],
    *,
    value_getter,
) -> dict[str, Any]:
    comparisons = []
    for run in maintained_runs:
        run_label = str(run.get("run_label") or "<none>")
        maintained_value = [str(value) for value in (value_getter(run) or [])]
        divergence = first_divergence(maintained_value, split_value)
        comparisons.append(
            {
                "run_label": run_label,
                "first_divergence": divergence,
                "shared_prefix_length": shared_prefix_length(maintained_value, split_value),
                "maintained_value_preview": preview_sequence_value(maintained_value),
                "split_value_preview": preview_sequence_value(split_value),
            }
        )

    best_match = min(
        comparisons,
        key=lambda item: (
            0 if item["first_divergence"] == "none" else 1,
            -item["shared_prefix_length"],
            item["first_divergence"],
            item["run_label"],
        ),
        default=None,
    )

    return {
        "comparisons": comparisons,
        "best_match": best_match,
    }


def tokenize_text_for_similarity(value: Any) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(value or "").lower())


def summarize_split_text_against_maintained_runs(
    split_value: Any,
    maintained_runs: list[dict[str, Any]],
    *,
    value_getter,
) -> dict[str, Any]:
    split_tokens = tokenize_text_for_similarity(split_value)
    comparisons = []
    for run in maintained_runs:
        run_label = str(run.get("run_label") or "<none>")
        maintained_tokens = tokenize_text_for_similarity(value_getter(run))
        divergence = first_divergence(maintained_tokens, split_tokens)
        comparisons.append(
            {
                "run_label": run_label,
                "first_divergence": divergence,
                "shared_prefix_length": shared_prefix_length(maintained_tokens, split_tokens),
                "similarity_ratio": round(
                    difflib.SequenceMatcher(a=maintained_tokens, b=split_tokens).ratio(),
                    3,
                ),
            }
        )

    best_match = min(
        comparisons,
        key=lambda item: (
            0 if item["first_divergence"] == "none" else 1,
            -item["similarity_ratio"],
            -item["shared_prefix_length"],
            item["first_divergence"],
            item["run_label"],
        ),
        default=None,
    )

    return {
        "comparisons": comparisons,
        "best_match": best_match,
    }


def summarize_family_alignment(
    diff_path_families: list[dict[str, Any]],
    *,
    target_family_ids_key: str,
    target_families: list[dict[str, Any]],
) -> dict[str, Any]:
    source_families_are_pure = True
    target_to_source_families: dict[str, set[str]] = {}

    for family in diff_path_families:
        target_family_ids = [str(value) for value in (family.get(target_family_ids_key) or [])]
        if len(target_family_ids) != 1:
            source_families_are_pure = False
        for target_family_id in target_family_ids:
            target_to_source_families.setdefault(target_family_id, set()).add(str(family.get("family_id") or "<none>"))

    target_family_ids = [str(entry.get("family_id") or "<none>") for entry in target_families]
    target_families_stay_distinct = all(len(source_ids) <= 1 for source_ids in target_to_source_families.values())
    mixed_source_family_ids = [
        str(family.get("family_id") or "<none>")
        for family in diff_path_families
        if len(family.get(target_family_ids_key) or []) != 1
    ]
    split_target_family_ids = sorted(
        target_family_id
        for target_family_id, source_ids in target_to_source_families.items()
        if len(source_ids) > 1
    )
    uncovered_target_family_ids = [
        target_family_id
        for target_family_id in target_family_ids
        if target_family_id not in target_to_source_families
    ]
    exact_one_to_one = (
        source_families_are_pure
        and target_families_stay_distinct
        and len(target_to_source_families) == len(target_family_ids)
        and len(diff_path_families) == len(target_family_ids)
    )

    relation = "exact-one-to-one"
    if not exact_one_to_one:
        relation_parts = []
        if not source_families_are_pure:
            relation_parts.append("mixed-source")
        if not target_families_stay_distinct:
            relation_parts.append("split-target")
        if uncovered_target_family_ids:
            relation_parts.append("uncovered-target")
        relation = "+".join(relation_parts) or "non-exact"

    return {
        "vector_families_are_pure": source_families_are_pure,
        "source_families_are_pure": source_families_are_pure,
        "target_families_stay_distinct": target_families_stay_distinct,
        "exact_one_to_one": exact_one_to_one,
        "relation": relation,
        "source_family_count": len(diff_path_families),
        "target_family_count": len(target_family_ids),
        "matched_target_family_count": len(target_to_source_families),
        "mixed_vector_family_ids": mixed_source_family_ids,
        "mixed_source_family_ids": mixed_source_family_ids,
        "split_target_family_ids": split_target_family_ids,
        "uncovered_target_family_ids": uncovered_target_family_ids,
    }


def render_family_alignment_status(alignment: dict[str, Any] | None) -> str:
    alignment = alignment or {}
    if alignment.get("exact_one_to_one"):
        return "yes"

    detail_parts = []
    mixed_source_family_ids = [str(value) for value in (alignment.get("mixed_source_family_ids") or alignment.get("mixed_vector_family_ids") or [])]
    split_target_family_ids = [str(value) for value in (alignment.get("split_target_family_ids") or [])]
    uncovered_target_family_ids = [str(value) for value in (alignment.get("uncovered_target_family_ids") or [])]

    if mixed_source_family_ids:
        detail_parts.append("mixed-source=" + ",".join(mixed_source_family_ids))
    elif alignment.get("source_families_are_pure") is False or alignment.get("vector_families_are_pure") is False:
        detail_parts.append("mixed-source")

    if split_target_family_ids:
        detail_parts.append("split-target=" + ",".join(split_target_family_ids))
    elif alignment.get("target_families_stay_distinct") is False:
        detail_parts.append("split-target")

    if uncovered_target_family_ids:
        detail_parts.append("uncovered-target=" + ",".join(uncovered_target_family_ids))

    if not detail_parts and alignment.get("relation") and alignment.get("relation") != "non-exact":
        detail_parts.append(str(alignment.get("relation")))

    return "no" + (f"[{'; '.join(detail_parts)}]" if detail_parts else "")


def annotate_relation_family_with_maintained_families(
    relation_family: dict[str, Any],
    *,
    maintained_families: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    diff_path_families = []

    for index, family in enumerate(relation_family.get("diff_path_families") or [], start=1):
        annotated_family = dict(family)
        annotated_family["family_id"] = f"diff-path-family-{index}"
        for family_name, summary in maintained_families.items():
            family_ids = sorted({
                str(summary.get("run_to_family_id", {}).get(run_label))
                for run_label in (family.get("run_labels") or [])
                if summary.get("run_to_family_id", {}).get(run_label) is not None
            })
            annotated_family[f"{family_name}_family_ids"] = family_ids
            annotated_family[f"{family_name}_family_previews"] = [
                summary.get("families_by_id", {}).get(family_id, {}).get("value_preview", "<none>")
                for family_id in family_ids
            ]
        diff_path_families.append(annotated_family)

    annotated = dict(relation_family)
    annotated["diff_path_families"] = diff_path_families
    annotated["maintained_family_alignment"] = {
        family_name: summarize_family_alignment(
            diff_path_families,
            target_family_ids_key=f"{family_name}_family_ids",
            target_families=summary.get("families") or [],
        )
        for family_name, summary in maintained_families.items()
    }

    best_match = annotated.get("best_match")
    if best_match:
        best_match = dict(best_match)
        run_label = str(best_match.get("run_label") or "")
        for family_name, summary in maintained_families.items():
            family_id = summary.get("run_to_family_id", {}).get(run_label)
            best_match[f"{family_name}_family_id"] = family_id
            best_match[f"{family_name}_family_preview"] = summary.get("families_by_id", {}).get(family_id, {}).get("value_preview")
        annotated["best_match"] = best_match

    annotated["exact_match_family_ids"] = {
        family_name: sorted({
            str(summary.get("run_to_family_id", {}).get(run_label))
            for run_label in (annotated.get("exact_match_labels") or [])
            if summary.get("run_to_family_id", {}).get(run_label) is not None
        }) or None
        for family_name, summary in maintained_families.items()
    }
    return annotated


def typed_plan_signature_from_run(run_report: dict[str, Any]) -> list[str]:
    row = typed_plan_row_from_run(run_report)
    if row is None:
        return []
    return [str(value) for value in (row.get("query_signature") or [])]


def typed_plan_row_from_run(run_report: dict[str, Any]) -> dict[str, Any] | None:
    typed_plan_rows = run_report.get("typed_plan_rows") or []
    if not typed_plan_rows:
        return None
    row = typed_plan_rows[0]
    return row if isinstance(row, dict) else None


def typed_plan_query_plan_from_run(run_report: dict[str, Any]) -> list[str]:
    row = typed_plan_row_from_run(run_report)
    if row is None:
        return []
    return [str(value) for value in (row.get("query_plan") or [])]


def typed_plan_non_hyde_query_from_run(run_report: dict[str, Any]) -> list[str]:
    query_plan = typed_plan_query_plan_from_run(run_report)
    return [
        step
        for step in query_plan
        if step.partition(":")[0].strip().lower() != "hyde"
    ]


def typed_plan_first_non_hyde_query_from_run(run_report: dict[str, Any]) -> str | None:
    return typed_plan_nth_non_hyde_query_from_run(run_report, 1)


def typed_plan_second_non_hyde_query_from_run(run_report: dict[str, Any]) -> str | None:
    return typed_plan_nth_non_hyde_query_from_run(run_report, 2)


def typed_plan_nth_non_hyde_query_from_run(run_report: dict[str, Any], position: int) -> str | None:
    if position <= 0:
        return None
    non_hyde_steps = typed_plan_non_hyde_query_from_run(run_report)
    index = position - 1
    return non_hyde_steps[index] if len(non_hyde_steps) > index else None


def typed_plan_third_non_hyde_query_from_run(run_report: dict[str, Any]) -> str | None:
    return typed_plan_nth_non_hyde_query_from_run(run_report, 3)


def typed_plan_fourth_non_hyde_query_from_run(run_report: dict[str, Any]) -> str | None:
    return typed_plan_nth_non_hyde_query_from_run(run_report, 4)


def typed_plan_hyde_text_from_run(run_report: dict[str, Any]) -> str | None:
    return typed_plan_hyde_text(typed_plan_row_from_run(run_report))


def revealed_typed_query_from_run(run_report: dict[str, Any]) -> list[str]:
    return [str(value) for value in (run_report.get("revealed_typed_query") or [])]


def revealed_nth_typed_query_from_run(run_report: dict[str, Any], position: int) -> str | None:
    if position <= 0:
        return None
    revealed_steps = revealed_typed_query_from_run(run_report)
    index = position - 1
    return revealed_steps[index] if len(revealed_steps) > index else None


def revealed_first_typed_query_from_run(run_report: dict[str, Any]) -> str | None:
    return revealed_nth_typed_query_from_run(run_report, 1)


def revealed_second_typed_query_from_run(run_report: dict[str, Any]) -> str | None:
    return revealed_nth_typed_query_from_run(run_report, 2)


def revealed_third_typed_query_from_run(run_report: dict[str, Any]) -> str | None:
    return revealed_nth_typed_query_from_run(run_report, 3)


def revealed_fourth_typed_query_from_run(run_report: dict[str, Any]) -> str | None:
    return revealed_nth_typed_query_from_run(run_report, 4)


def revealed_hyde_text_from_run(run_report: dict[str, Any]) -> str | None:
    value = run_report.get("revealed_hyde_text")
    if isinstance(value, str) and value.strip():
        return value
    return None


def query_document_text_from_run(run_report: dict[str, Any]) -> str | None:
    value = run_report.get("query_document_text")
    if isinstance(value, str) and value.strip():
        return value
    replay_query = run_report.get("replay_query")
    if isinstance(replay_query, str) and replay_query.strip():
        return replay_query
    return None


def query_document_signature_from_run(run_report: dict[str, Any]) -> list[str]:
    signature = run_report.get("query_document_signature")
    if isinstance(signature, list):
        normalized = [str(value).strip() for value in signature if str(value).strip()]
        if normalized:
            return normalized
    text = query_document_text_from_run(run_report)
    if not text:
        return []
    return normalize_expansion_signature(text.splitlines())


def query_document_nth_query_from_run(run_report: dict[str, Any], position: int) -> str | None:
    if position <= 0:
        return None
    query_document_signature = query_document_signature_from_run(run_report)
    index = position - 1
    return query_document_signature[index] if len(query_document_signature) > index else None


def query_document_first_query_from_run(run_report: dict[str, Any]) -> str | None:
    return query_document_nth_query_from_run(run_report, 1)


def query_document_second_query_from_run(run_report: dict[str, Any]) -> str | None:
    return query_document_nth_query_from_run(run_report, 2)


def query_document_third_query_from_run(run_report: dict[str, Any]) -> str | None:
    return query_document_nth_query_from_run(run_report, 3)


def query_document_fourth_query_from_run(run_report: dict[str, Any]) -> str | None:
    return query_document_nth_query_from_run(run_report, 4)


def query_document_run_report(run: MaintainedRun) -> dict[str, Any]:
    return run.replay_record or run.record


def summarize_run_against_split(run: MaintainedRun, split: SplitBundle) -> dict[str, Any]:
    split_order = [normalize_file_label(value) for value in split.summary.get("qmd_order") or []]
    split_query_document_source = replay_query_source_from_record(split.summary) or replay_query_source_from_record(split.qmd_command)
    split_query_document_signature = query_document_signature_from_run(split.summary)
    split_revealed_typed_query = [
        line.strip()
        for line in str(split.summary.get("revealed_typed_query") or "").splitlines()
        if line.strip()
    ] or read_revealed_typed_query_steps_from_capture_dir(split.summary_path.parent / "qmd")
    split_revealed_hyde_text = revealed_hyde_text_from_prelude(
        [str(value) for value in (split.summary.get("qmd_expansion_prelude") or [])]
    ) or read_revealed_hyde_text_from_capture_dir(split.summary_path.parent / "qmd")
    run_order = [str(value) for value in run.record.get("normalized_files") or []]
    split_signature = normalize_expansion_signature(split.summary.get("qmd_expansion_prelude") or [])
    run_signature = [str(value) for value in run.record.get("expansion_signature") or []]
    run_typed_rows = run.post_snapshot.typed_plan_rows()
    split_typed_rows = split.post_snapshot.typed_plan_rows()
    run_pre_manifest_structure = run.pre_snapshot.canonical_qmd_home_manifest_structure()
    split_pre_manifest_structure = split.pre_snapshot.canonical_qmd_home_manifest_structure()
    run_post_manifest_structure = run.post_snapshot.canonical_qmd_home_manifest_structure()
    split_post_manifest_structure = split.post_snapshot.canonical_qmd_home_manifest_structure()
    run_pre_manifest_content = run.pre_snapshot.canonical_qmd_home_manifest_content()
    split_pre_manifest_content = split.pre_snapshot.canonical_qmd_home_manifest_content()
    run_post_manifest_content = run.post_snapshot.canonical_qmd_home_manifest_content()
    split_post_manifest_content = split.post_snapshot.canonical_qmd_home_manifest_content()
    run_pre_raw_vector_index = run.pre_snapshot.raw_vector_index_tables()
    split_pre_raw_vector_index = split.pre_snapshot.raw_vector_index_tables()
    run_post_raw_vector_index = run.post_snapshot.raw_vector_index_tables()
    split_post_raw_vector_index = split.post_snapshot.raw_vector_index_tables()
    run_pre_vector_index = run.pre_snapshot.canonical_vector_index_tables()
    split_pre_vector_index = split.pre_snapshot.canonical_vector_index_tables()
    run_post_vector_index = run.post_snapshot.canonical_vector_index_tables()
    split_post_vector_index = split.post_snapshot.canonical_vector_index_tables()
    run_pre_vector_index_shape = run.pre_snapshot.canonical_vector_index_shape_tables()
    split_pre_vector_index_shape = split.pre_snapshot.canonical_vector_index_shape_tables()
    run_post_vector_index_shape = run.post_snapshot.canonical_vector_index_shape_tables()
    split_post_vector_index_shape = split.post_snapshot.canonical_vector_index_shape_tables()
    run_pre_vector_index_semantics = run.pre_snapshot.canonical_vector_index_semantics()
    split_pre_vector_index_semantics = split.pre_snapshot.canonical_vector_index_semantics()
    run_post_vector_index_semantics = run.post_snapshot.canonical_vector_index_semantics()
    split_post_vector_index_semantics = split.post_snapshot.canonical_vector_index_semantics()
    pre_vector_semantics_available = run_pre_vector_index_semantics is not None and split_pre_vector_index_semantics is not None
    post_vector_semantics_available = run_post_vector_index_semantics is not None and split_post_vector_index_semantics is not None
    run_command_context = canonical_command_context(run.post_snapshot, run.record)
    split_command_context = canonical_command_context(split.post_snapshot, split.qmd_command)
    run_semantic_command_context = semantic_command_context(run.post_snapshot, run.record)
    split_semantic_command_context = semantic_command_context(split.post_snapshot, split.qmd_command)
    pre_vector_index_table_relations = summarize_named_table_relations(
        run.pre_snapshot,
        split.pre_snapshot,
        table_names=VECTOR_INDEX_TABLE_NAMES,
        shape_table_names=VECTOR_INDEX_TABLE_NAMES,
    )
    post_vector_index_table_relations = summarize_named_table_relations(
        run.post_snapshot,
        split.post_snapshot,
        table_names=VECTOR_INDEX_TABLE_NAMES,
        shape_table_names=VECTOR_INDEX_TABLE_NAMES,
    )
    pre_content_vectors_relation = summarize_named_table_relations(
        run.pre_snapshot,
        split.pre_snapshot,
        table_names=("content_vectors",),
    )["content_vectors"]
    post_content_vectors_relation = summarize_named_table_relations(
        run.post_snapshot,
        split.post_snapshot,
        table_names=("content_vectors",),
    )["content_vectors"]
    run_query_document_report = query_document_run_report(run)

    return {
        "run_label": run.run_label,
        "order": run_order,
        "order_match_prefix": order_match_score(run_order, split_order),
        "order_first_divergence": first_divergence(run_order, split_order),
        "query_count": run.record.get("query_count"),
        "expansion_signature": run_signature,
        "expansion_signature_first_divergence": first_divergence(run_signature, split_signature),
        "canonical_pre_parsed_config_relation": relation(run.pre_snapshot.canonical_parsed_config(), split.pre_snapshot.canonical_parsed_config()),
        "canonical_post_parsed_config_relation": relation(run.post_snapshot.canonical_parsed_config(), split.post_snapshot.canonical_parsed_config()),
        "canonical_pre_documents_relation": relation(run.pre_snapshot.canonical_table_rows("documents"), split.pre_snapshot.canonical_table_rows("documents")),
        "canonical_post_documents_relation": relation(run.post_snapshot.canonical_table_rows("documents"), split.post_snapshot.canonical_table_rows("documents")),
        "canonical_pre_content_relation": relation(run.pre_snapshot.canonical_table_rows("content"), split.pre_snapshot.canonical_table_rows("content")),
        "canonical_post_content_relation": relation(run.post_snapshot.canonical_table_rows("content"), split.post_snapshot.canonical_table_rows("content")),
        "canonical_pre_content_vectors_relation": relation(run.pre_snapshot.canonical_table_rows("content_vectors"), split.pre_snapshot.canonical_table_rows("content_vectors")),
        "canonical_post_content_vectors_relation": relation(run.post_snapshot.canonical_table_rows("content_vectors"), split.post_snapshot.canonical_table_rows("content_vectors")),
        "canonical_pre_manifest_structure_relation": relation(run_pre_manifest_structure, split_pre_manifest_structure),
        "canonical_post_manifest_structure_relation": relation(run_post_manifest_structure, split_post_manifest_structure),
        "canonical_pre_manifest_content_relation": relation(run_pre_manifest_content, split_pre_manifest_content),
        "canonical_post_manifest_content_relation": relation(run_post_manifest_content, split_post_manifest_content),
        "canonical_pre_manifest_content_diff_paths": differing_paths(run_pre_manifest_content, split_pre_manifest_content),
        "canonical_post_manifest_content_diff_paths": differing_paths(run_post_manifest_content, split_post_manifest_content),
        "canonical_pre_workspace_manifest_structure_relation": relation(
            run.pre_snapshot.canonical_workspace_manifest_structure(),
            split.pre_snapshot.canonical_workspace_manifest_structure(),
        ),
        "canonical_post_workspace_manifest_structure_relation": relation(
            run.post_snapshot.canonical_workspace_manifest_structure(),
            split.post_snapshot.canonical_workspace_manifest_structure(),
        ),
        "canonical_pre_workspace_manifest_content_relation": relation(
            run.pre_snapshot.canonical_workspace_manifest_content(),
            split.pre_snapshot.canonical_workspace_manifest_content(),
        ),
        "canonical_post_workspace_manifest_content_relation": relation(
            run.post_snapshot.canonical_workspace_manifest_content(),
            split.post_snapshot.canonical_workspace_manifest_content(),
        ),
        "canonical_pre_workspace_manifest_content_diff_paths": differing_paths(
            run.pre_snapshot.canonical_workspace_manifest_content(),
            split.pre_snapshot.canonical_workspace_manifest_content(),
        ),
        "canonical_post_workspace_manifest_content_diff_paths": differing_paths(
            run.post_snapshot.canonical_workspace_manifest_content(),
            split.post_snapshot.canonical_workspace_manifest_content(),
        ),
        "raw_pre_vector_index_relation": relation(run_pre_raw_vector_index, split_pre_raw_vector_index),
        "raw_post_vector_index_relation": relation(run_post_raw_vector_index, split_post_raw_vector_index),
        "raw_pre_vector_index_diff_paths": differing_value_paths(run_pre_raw_vector_index, split_pre_raw_vector_index),
        "raw_post_vector_index_diff_paths": differing_value_paths(run_post_raw_vector_index, split_post_raw_vector_index),
        "canonical_pre_vector_index_relation": relation(run_pre_vector_index, split_pre_vector_index),
        "canonical_post_vector_index_relation": relation(run_post_vector_index, split_post_vector_index),
        "canonical_pre_vector_index_diff_paths": differing_value_paths(run_pre_vector_index, split_pre_vector_index),
        "canonical_post_vector_index_diff_paths": differing_value_paths(run_post_vector_index, split_post_vector_index),
        "canonical_pre_vector_index_shape_relation": relation(run_pre_vector_index_shape, split_pre_vector_index_shape),
        "canonical_post_vector_index_shape_relation": relation(run_post_vector_index_shape, split_post_vector_index_shape),
        "canonical_pre_vector_index_shape_diff_paths": differing_value_paths(run_pre_vector_index_shape, split_pre_vector_index_shape),
        "canonical_post_vector_index_shape_diff_paths": differing_value_paths(run_post_vector_index_shape, split_post_vector_index_shape),
        "canonical_pre_vector_index_semantics_relation": relation(run_pre_vector_index_semantics, split_pre_vector_index_semantics) if pre_vector_semantics_available else "unavailable",
        "canonical_post_vector_index_semantics_relation": relation(run_post_vector_index_semantics, split_post_vector_index_semantics) if post_vector_semantics_available else "unavailable",
        "canonical_pre_vector_index_semantics_diff_paths": differing_value_paths(run_pre_vector_index_semantics, split_pre_vector_index_semantics) if pre_vector_semantics_available else [],
        "canonical_post_vector_index_semantics_diff_paths": differing_value_paths(run_post_vector_index_semantics, split_post_vector_index_semantics) if post_vector_semantics_available else [],
        "pre_vector_index_table_relations": pre_vector_index_table_relations,
        "post_vector_index_table_relations": post_vector_index_table_relations,
        "pre_content_vectors_table_relation": pre_content_vectors_relation,
        "post_content_vectors_table_relation": post_content_vectors_relation,
        "canonical_pre_workspace_relation": relation(run.pre_snapshot.canonical_workspace_summary(), split.pre_snapshot.canonical_workspace_summary()),
        "canonical_post_workspace_relation": relation(run.post_snapshot.canonical_workspace_summary(), split.post_snapshot.canonical_workspace_summary()),
        "canonical_pre_paths_relation": relation(run.pre_snapshot.canonical_paths_summary(), split.pre_snapshot.canonical_paths_summary()),
        "canonical_post_paths_relation": relation(run.post_snapshot.canonical_paths_summary(), split.post_snapshot.canonical_paths_summary()),
        "canonical_pre_models_relation": relation(run.pre_snapshot.canonical_models_summary(), split.pre_snapshot.canonical_models_summary()),
        "canonical_post_models_relation": relation(run.post_snapshot.canonical_models_summary(), split.post_snapshot.canonical_models_summary()),
        "canonical_pre_models_diff_paths": models_entry_diff_paths(run.pre_snapshot.canonical_models_summary(), split.pre_snapshot.canonical_models_summary()),
        "canonical_post_models_diff_paths": models_entry_diff_paths(run.post_snapshot.canonical_models_summary(), split.post_snapshot.canonical_models_summary()),
        "canonical_command_context_relation": relation(run_command_context, split_command_context),
        "canonical_command_context_diff_paths": differing_value_paths(run_command_context, split_command_context),
        "semantic_command_context": run_semantic_command_context,
        "semantic_command_context_relation": relation(run_semantic_command_context, split_semantic_command_context),
        "semantic_command_context_diff_paths": differing_value_paths(run_semantic_command_context, split_semantic_command_context),
        "semantic_command_context_normalizes_canonical_diff": bool(
            relation(run_command_context, split_command_context) == "different"
            and relation(run_semantic_command_context, split_semantic_command_context) == "same"
        ),
        "canonical_pre_store_collections_relation": relation(run.pre_snapshot.canonical_store_collections_rows(), split.pre_snapshot.canonical_store_collections_rows()),
        "canonical_post_store_collections_relation": relation(run.post_snapshot.canonical_store_collections_rows(), split.post_snapshot.canonical_store_collections_rows()),
        "canonical_post_store_config_relation": relation(run.post_snapshot.canonical_store_config_rows(), split.post_snapshot.canonical_store_config_rows()),
        "store_config_hash_match": run.post_snapshot.summary.get("store_config_hash_match"),
        "typed_plan_rows": run_typed_rows,
        "typed_plan_hashes": [row.get("hash") for row in run_typed_rows],
        "query_document_source": run.query_document_source,
        "query_document_source_relation": relation(run.query_document_source, split_query_document_source),
        "query_document_signature": query_document_signature_from_run(run_query_document_report),
        "query_document_signature_first_divergence": first_divergence(
            query_document_signature_from_run(run_query_document_report),
            split_query_document_signature,
        ),
        "revealed_typed_query": run.revealed_typed_query_steps,
        "revealed_hyde_text": run.revealed_hyde_text,
        "revealed_typed_query_signature": normalize_expansion_signature(run.revealed_typed_query_steps),
        "revealed_typed_query_first_divergence": first_divergence(
            run.revealed_typed_query_steps,
            split_revealed_typed_query,
        ),
        "revealed_hyde_text_relation": relation(run.revealed_hyde_text, split_revealed_hyde_text),
        "typed_plan_comparison": summarize_typed_plan_pair(
            run_typed_rows[0] if run_typed_rows else None,
            split_typed_rows[0] if split_typed_rows else None,
        ),
        "llm_cache_preserved_input_inventory": summarize_llm_cache_preserved_input_snapshot(
            run.post_snapshot,
        ),
        "llm_cache_preserved_input_comparison": summarize_llm_cache_preserved_input_snapshot_pair(
            run.post_snapshot,
            split.post_snapshot,
        ),
        "llm_cache_column_inventory_comparison": summarize_llm_cache_column_inventory_snapshot_pair(
            run.post_snapshot,
            split.post_snapshot,
        ),
        "non_typed_llm_cache_rows_comparison": summarize_llm_cache_non_typed_row_snapshot_pair(
            run.post_snapshot,
            split.post_snapshot,
        ),
        "typed_plan_signature_first_divergence": first_divergence(
            run_typed_rows[0]["query_signature"] if run_typed_rows else [],
            split_typed_rows[0]["query_signature"] if split_typed_rows else [],
        ),
    }


def llm_cache_result_digests(snapshot: Snapshot | None) -> set[str]:
    if snapshot is None:
        return set()
    digests: set[str] = set()
    for row in snapshot.llm_cache_rows:
        digest = row.get("result_digest") or digest_result_text(row.get("result"))
        if isinstance(digest, str) and digest:
            digests.add(digest)
    return digests


def llm_cache_result_digest(row: dict[str, Any]) -> str | None:
    digest = row.get("result_digest") or digest_result_text(row.get("result"))
    if isinstance(digest, str) and digest:
        return digest
    return None


def llm_cache_row_kind(row: dict[str, Any] | None) -> str | None:
    if not isinstance(row, dict):
        return None

    result_summary = row.get("result_summary")
    if isinstance(result_summary, dict):
        kind = result_summary.get("kind")
        if isinstance(kind, str) and kind:
            return kind

    result = row.get("result")
    if isinstance(result, str):
        try:
            parsed = json.loads(result)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list) and parsed:
            typed_steps = 0
            for item in parsed:
                if not isinstance(item, dict):
                    typed_steps = 0
                    break
                if not isinstance(item.get("type"), str) or not isinstance(item.get("query"), str):
                    typed_steps = 0
                    break
                typed_steps += 1
            if typed_steps:
                return "typed-query-plan"

    return None


def llm_cache_non_typed_rows(snapshot: Snapshot | None) -> list[dict[str, Any]]:
    if snapshot is None:
        return []
    return [
        row
        for row in snapshot.llm_cache_rows
        if llm_cache_row_kind(row) != "typed-query-plan"
    ]


def summarize_non_typed_llm_cache_row(row: dict[str, Any]) -> dict[str, Any]:
    kind = llm_cache_row_kind(row) or "<unknown>"
    digest = llm_cache_result_digest(row)
    result_summary = row.get("result_summary")
    preview = None
    if isinstance(result_summary, dict):
        preview = preview_text(result_summary.get("preview"))
    if preview is None:
        preview = preview_text(row.get("result"))

    brief = {
        "kind": kind,
        "result_digest_prefix": (digest or "")[:12] or None,
    }
    if preview is not None:
        brief["preview"] = preview
    return brief


def llm_cache_non_typed_row_signature(row: dict[str, Any]) -> tuple[str, str]:
    return (
        llm_cache_row_kind(row) or "<unknown>",
        llm_cache_result_digest(row) or digest_result_text(row.get("result")) or "<none>",
    )


def summarize_llm_cache_non_typed_row_snapshot_pair(
    left_snapshot: Snapshot | None,
    right_snapshot: Snapshot | None,
) -> dict[str, Any]:
    left_rows = llm_cache_non_typed_rows(left_snapshot)
    right_rows = llm_cache_non_typed_rows(right_snapshot)

    left_counter = Counter(llm_cache_non_typed_row_signature(row) for row in left_rows)
    right_counter = Counter(llm_cache_non_typed_row_signature(row) for row in right_rows)

    left_kind_counts = Counter(kind for kind, _digest in left_counter.elements())
    right_kind_counts = Counter(kind for kind, _digest in right_counter.elements())

    left_only_counter = left_counter - right_counter
    right_only_counter = right_counter - left_counter
    shared_counter = left_counter & right_counter

    left_unmatched_rows = list(left_rows)
    right_unmatched_rows = list(right_rows)
    shared_rows: list[dict[str, Any]] = []

    for signature, count in shared_counter.items():
        for _index in range(count):
            left_match_index = next(
                (
                    index
                    for index, row in enumerate(left_unmatched_rows)
                    if llm_cache_non_typed_row_signature(row) == signature
                ),
                None,
            )
            right_match_index = next(
                (
                    index
                    for index, row in enumerate(right_unmatched_rows)
                    if llm_cache_non_typed_row_signature(row) == signature
                ),
                None,
            )
            if left_match_index is None or right_match_index is None:
                continue
            left_row = left_unmatched_rows.pop(left_match_index)
            right_row = right_unmatched_rows.pop(right_match_index)
            shared_rows.append(
                {
                    "left": summarize_non_typed_llm_cache_row(left_row),
                    "right": summarize_non_typed_llm_cache_row(right_row),
                }
            )

    return {
        "relation": relation(sorted(left_counter.items()), sorted(right_counter.items())),
        "shared_count": sum(shared_counter.values()),
        "left_only_count": sum(left_only_counter.values()),
        "right_only_count": sum(right_only_counter.values()),
        "kind_counts_relation": relation(dict(left_kind_counts), dict(right_kind_counts)),
        "kind_counts": {
            "left": dict(left_kind_counts),
            "right": dict(right_kind_counts),
        },
        "shared_rows": shared_rows[:6],
        "left_only_rows": [summarize_non_typed_llm_cache_row(row) for row in left_unmatched_rows[:6]],
        "right_only_rows": [summarize_non_typed_llm_cache_row(row) for row in right_unmatched_rows[:6]],
    }


def llm_cache_rowid(row: dict[str, Any] | None) -> int | str | None:
    if not isinstance(row, dict):
        return None

    rowid = row.get("rowid")
    if isinstance(rowid, bool):
        return None
    if isinstance(rowid, int):
        return rowid
    if isinstance(rowid, float) and rowid.is_integer():
        return int(rowid)
    if isinstance(rowid, str) and rowid.strip():
        return rowid.strip()
    return None


def normalize_column_names(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return sorted({str(item) for item in value if item is not None and str(item)})


def llm_cache_extra_capture_columns(columns: list[str]) -> list[str]:
    return [column for column in columns if column not in BASE_LLM_CACHE_ROW_COLUMNS]


def snapshot_llm_cache_row_columns(snapshot: Snapshot | None) -> list[str]:
    if snapshot is None:
        return []

    columns = normalize_column_names(snapshot.sqlite_summary_value("llm_cache_columns"))
    if columns:
        return columns

    raw_rows = snapshot.sqlite_summary_value("llm_cache")
    if isinstance(raw_rows, list):
        return sorted(
            {
                str(key)
                for row in raw_rows
                if isinstance(row, dict)
                for key in row.keys()
                if str(key)
            }
        )

    return []


def snapshot_llm_cache_extra_columns(snapshot: Snapshot | None) -> list[str]:
    return llm_cache_extra_capture_columns(snapshot_llm_cache_row_columns(snapshot))


def llm_cache_preserved_input_digest(row: dict[str, Any]) -> str | None:
    digest = row.get("preserved_input_digest")
    if isinstance(digest, str) and digest:
        return digest
    return None


def llm_cache_preserved_input_columns(row: dict[str, Any] | None) -> list[str]:
    if not isinstance(row, dict):
        return []
    return [str(item) for item in (row.get("preserved_input_columns") or []) if item is not None]


def llm_cache_preserved_input_summary(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(row, dict):
        return None
    summary = row.get("preserved_input_summary")
    if isinstance(summary, dict) and summary:
        return summary
    return None


def llm_cache_preserved_input_summary_brief(row: dict[str, Any] | None) -> dict[str, str]:
    summary = llm_cache_preserved_input_summary(row)
    if not isinstance(summary, dict):
        return {}

    brief: dict[str, str] = {}
    for key in sorted(summary):
        value = summary[key]
        key_text = str(key)
        if isinstance(value, dict):
            kind = value.get("kind")
            if isinstance(kind, str) and kind:
                brief[key_text] = kind
                continue
        brief[key_text] = type(value).__name__
    return brief


def llm_cache_row_columns(row: dict[str, Any] | None) -> list[str]:
    if not isinstance(row, dict):
        return []
    return normalize_column_names(row.get("llm_cache_row_columns"))


def llm_cache_extra_columns(row: dict[str, Any] | None) -> list[str]:
    if not isinstance(row, dict):
        return []

    columns = normalize_column_names(row.get("llm_cache_extra_columns"))
    if columns:
        return columns

    return llm_cache_extra_capture_columns(llm_cache_row_columns(row))


def llm_cache_row_has_preserved_input(row: dict[str, Any] | None) -> bool:
    return bool(
        llm_cache_preserved_input_digest(row or {}) is not None
        or llm_cache_preserved_input_columns(row)
        or llm_cache_preserved_input_summary(row) is not None
    )


def snapshot_llm_cache_preserved_input_columns(snapshot: Snapshot | None) -> list[str]:
    if snapshot is None:
        return []

    columns = snapshot.sqlite_summary_value("llm_cache_preserved_input_columns")
    if isinstance(columns, list):
        normalized_columns = sorted({str(item) for item in columns if item is not None})
        if normalized_columns:
            return normalized_columns

    return sorted(
        {
            column
            for row in snapshot.llm_cache_rows
            for column in llm_cache_preserved_input_columns(row)
        }
    )


def snapshot_llm_cache_preserved_input_digests(snapshot: Snapshot | None) -> list[str]:
    if snapshot is None:
        return []

    digests = snapshot.sqlite_summary_value("llm_cache_preserved_input_digests")
    if isinstance(digests, list):
        normalized_digests = sorted({str(item) for item in digests if isinstance(item, str) and item})
        if normalized_digests:
            return normalized_digests

    return sorted(
        {
            digest
            for row in snapshot.llm_cache_rows
            if (digest := llm_cache_preserved_input_digest(row)) is not None
        }
    )


def snapshot_llm_cache_preserved_input_signature(snapshot: Snapshot | None) -> str | None:
    if snapshot is None:
        return None

    signature = snapshot.sqlite_summary_value("llm_cache_preserved_input_signature")
    if isinstance(signature, str) and signature:
        return signature

    digests = snapshot_llm_cache_preserved_input_digests(snapshot)
    if not digests:
        return None
    return digest_value(digests)


def summarize_llm_cache_preserved_input_snapshot(snapshot: Snapshot | None) -> dict[str, Any]:
    columns = snapshot_llm_cache_preserved_input_columns(snapshot)
    digests = snapshot_llm_cache_preserved_input_digests(snapshot)
    signature = snapshot_llm_cache_preserved_input_signature(snapshot)
    row_count = sum(1 for row in ((snapshot.llm_cache_rows if snapshot else []) or []) if llm_cache_row_has_preserved_input(row))
    capture_present = bool(columns or digests or signature or row_count)

    brief = {
        "row_count": row_count,
        "digest_count": len(digests),
    }
    if columns:
        brief["columns"] = columns
    if signature:
        brief["signature_prefix"] = signature[:12]

    return {
        "capture_present": capture_present,
        "row_count": row_count,
        "digest_count": len(digests),
        "columns": columns,
        "digests": digests,
        "signature": signature,
        "brief": brief,
    }


def summarize_llm_cache_preserved_input_snapshot_pair(
    left_snapshot: Snapshot | None,
    right_snapshot: Snapshot | None,
) -> dict[str, Any]:
    left = summarize_llm_cache_preserved_input_snapshot(left_snapshot)
    right = summarize_llm_cache_preserved_input_snapshot(right_snapshot)

    return {
        "capture": {
            "left": left.get("capture_present", False),
            "right": right.get("capture_present", False),
        },
        "capture_relation": relation(left.get("capture_present"), right.get("capture_present")),
        "row_count_relation": relation(left.get("row_count"), right.get("row_count")),
        "digest_count_relation": relation(left.get("digest_count"), right.get("digest_count")),
        "columns_relation": relation(left.get("columns"), right.get("columns")),
        "signature_relation": relation(left.get("signature"), right.get("signature")),
        "briefs": {
            "left": left.get("brief") or {},
            "right": right.get("brief") or {},
        },
    }


def summarize_llm_cache_column_inventory_snapshot_pair(
    left_snapshot: Snapshot | None,
    right_snapshot: Snapshot | None,
) -> dict[str, Any]:
    left_row_columns = snapshot_llm_cache_row_columns(left_snapshot)
    right_row_columns = snapshot_llm_cache_row_columns(right_snapshot)
    left_extra_columns = snapshot_llm_cache_extra_columns(left_snapshot)
    right_extra_columns = snapshot_llm_cache_extra_columns(right_snapshot)

    return {
        "llm_cache_row_columns_relation": relation(left_row_columns, right_row_columns),
        "llm_cache_row_columns": {
            "left": left_row_columns,
            "right": right_row_columns,
        },
        "llm_cache_extra_columns_relation": relation(left_extra_columns, right_extra_columns),
        "llm_cache_extra_columns": {
            "left": left_extra_columns,
            "right": right_extra_columns,
        },
    }


def render_preserved_input_capture_state(
    capture: dict[str, Any] | None,
    *,
    left_key: str,
    right_key: str,
    left_label: str,
    right_label: str,
) -> str:
    capture = capture or {}
    left_present = bool(capture.get(left_key))
    right_present = bool(capture.get(right_key))
    if left_present and right_present:
        return "present-both"
    if left_present:
        return f"{left_label}-only"
    if right_present:
        return f"{right_label}-only"
    return "missing-both"


def render_llm_cache_preserved_input_inventory_line(
    comparison: dict[str, Any] | None,
    *,
    label: str,
    left_key: str,
    right_key: str,
    left_label: str,
    right_label: str,
) -> str:
    comparison = comparison or {}
    capture_state = render_preserved_input_capture_state(
        comparison.get("capture"),
        left_key=left_key,
        right_key=right_key,
        left_label=left_label,
        right_label=right_label,
    )
    parts = [f"{label}: capture={capture_state}"]
    if capture_state != "missing-both":
        parts.append(f"rows={comparison.get('row_count_relation', '<none>')}")
        parts.append(f"digests={comparison.get('digest_count_relation', '<none>')}")
        parts.append(f"columns={comparison.get('columns_relation', '<none>')}")
        parts.append(f"signature={comparison.get('signature_relation', '<none>')}")
        briefs = comparison.get("briefs") or {}
        left_brief = briefs.get(left_key) or {}
        right_brief = briefs.get(right_key) or {}
        if left_brief or right_brief:
            parts.append(
                "briefs="
                + f"{left_label}={left_brief or '<none>'} | {right_label}={right_brief or '<none>'}"
            )
    return "; ".join(parts)


def render_llm_cache_column_inventory_line(
    comparison: dict[str, Any] | None,
    *,
    label: str,
    relation_key: str,
    columns_key: str,
    left_key: str,
    right_key: str,
    left_label: str,
    right_label: str,
) -> str:
    comparison = comparison or {}
    columns = comparison.get(columns_key) or {}
    left_columns = columns.get(left_key) or []
    right_columns = columns.get(right_key) or []
    return (
        f"{label}: {comparison.get(relation_key, '<none>')}; "
        + f"{left_label}={left_columns or '<none>'} | {right_label}={right_columns or '<none>'}"
    )


def render_llm_cache_rowid_line(
    comparison: dict[str, Any] | None,
    *,
    label: str,
    relation_key: str,
    rowids_key: str,
    left_key: str,
    right_key: str,
    left_label: str,
    right_label: str,
) -> str:
    comparison = comparison or {}
    rowids = comparison.get(rowids_key) or {}
    return (
        f"{label}: {comparison.get(relation_key, '<none>')}; "
        + f"{left_label}={rowids.get(left_key, '<none>')} | {right_label}={rowids.get(right_key, '<none>')}"
    )


def summarize_llm_cache_row_brief(row: dict[str, Any]) -> dict[str, Any]:
    brief: dict[str, Any] = {}

    rowid = llm_cache_rowid(row)
    if rowid is not None:
        brief["rowid"] = rowid

    hash_prefix = row.get("hash_prefix")
    if not isinstance(hash_prefix, str) or not hash_prefix:
        hash_value = row.get("hash")
        if isinstance(hash_value, str) and hash_value:
            hash_prefix = hash_value[:12]
    if isinstance(hash_prefix, str) and hash_prefix:
        brief["hash_prefix"] = hash_prefix

    result_digest = llm_cache_result_digest(row)
    if result_digest is not None:
        brief["result_digest_prefix"] = result_digest[:12]

    preserved_input_digest = llm_cache_preserved_input_digest(row)
    if preserved_input_digest is not None:
        brief["preserved_input_digest_prefix"] = preserved_input_digest[:12]

    preserved_input_columns = llm_cache_preserved_input_columns(row)
    if preserved_input_columns:
        brief["preserved_input_columns"] = preserved_input_columns

    preserved_input_summary_brief = llm_cache_preserved_input_summary_brief(row)
    if preserved_input_summary_brief:
        brief["preserved_input_kinds"] = preserved_input_summary_brief

    result_summary = row.get("result_summary")
    if isinstance(result_summary, dict):
        kind = result_summary.get("kind")
        if isinstance(kind, str) and kind:
            brief["kind"] = kind
        if kind == "typed-query-plan":
            query_signature = [
                str(item)
                for item in (
                    result_summary.get("query_signature")
                    or normalize_expansion_signature(result_summary.get("query_plan") or [])
                )
            ]
            if query_signature:
                brief["query_signature"] = query_signature
        preview = result_summary.get("preview")
        if isinstance(preview, str) and preview:
            brief["preview"] = preview_text(preview)

    return brief


def summarize_llm_cache_hash_reuse(default_snapshot: Snapshot | None, reset_post_snapshot: Snapshot | None) -> dict[str, Any]:
    if default_snapshot is None or reset_post_snapshot is None:
        return {}

    default_rows_by_hash: dict[str, list[dict[str, Any]]] = {}
    reset_rows_by_hash: dict[str, list[dict[str, Any]]] = {}
    for row in default_snapshot.llm_cache_rows:
        hash_value = row.get("hash")
        if isinstance(hash_value, str) and hash_value:
            default_rows_by_hash.setdefault(hash_value, []).append(row)
    for row in reset_post_snapshot.llm_cache_rows:
        hash_value = row.get("hash")
        if isinstance(hash_value, str) and hash_value:
            reset_rows_by_hash.setdefault(hash_value, []).append(row)

    shared_hashes = sorted(set(default_rows_by_hash) & set(reset_rows_by_hash))
    same_hash_different_result_rows: list[dict[str, Any]] = []
    same_hash_same_result_count = 0
    ambiguous_shared_hash_prefixes: list[str] = []

    for hash_value in shared_hashes:
        default_rows = default_rows_by_hash[hash_value]
        reset_rows = reset_rows_by_hash[hash_value]
        if len(default_rows) != 1 or len(reset_rows) != 1:
            ambiguous_shared_hash_prefixes.append(hash_value[:12])
            continue

        default_row = default_rows[0]
        reset_row = reset_rows[0]
        default_digest = llm_cache_result_digest(default_row)
        reset_digest = llm_cache_result_digest(reset_row)
        default_rowid = llm_cache_rowid(default_row)
        reset_rowid = llm_cache_rowid(reset_row)
        default_input_digest = llm_cache_preserved_input_digest(default_row)
        reset_input_digest = llm_cache_preserved_input_digest(reset_row)
        default_input_columns = llm_cache_preserved_input_columns(default_row)
        reset_input_columns = llm_cache_preserved_input_columns(reset_row)
        default_input_summary = llm_cache_preserved_input_summary(default_row)
        reset_input_summary = llm_cache_preserved_input_summary(reset_row)
        if default_digest == reset_digest:
            same_hash_same_result_count += 1
            continue

        same_hash_different_result_rows.append(
            {
                "hash_prefix": hash_value[:12],
                "default": summarize_llm_cache_row_brief(default_row),
                "reset": summarize_llm_cache_row_brief(reset_row),
                "kind_relation": relation(
                    (default_row.get("result_summary") or {}).get("kind"),
                    (reset_row.get("result_summary") or {}).get("kind"),
                ),
                "preserved_input_capture": {
                    "default": llm_cache_row_has_preserved_input(default_row),
                    "reset": llm_cache_row_has_preserved_input(reset_row),
                },
                "preserved_input_digest_relation": relation(
                    default_input_digest,
                    reset_input_digest,
                ),
                "rowid_relation": relation(default_rowid, reset_rowid),
                "preserved_input_columns_relation": relation(
                    default_input_columns,
                    reset_input_columns,
                ),
                "preserved_input_summary_relation": relation(
                    default_input_summary,
                    reset_input_summary,
                ),
                "result_digest_relation": relation(default_digest, reset_digest),
            }
        )

    return {
        "shared_hash_count": len(shared_hashes),
        "same_hash_same_result_count": same_hash_same_result_count,
        "same_hash_different_result_count": len(same_hash_different_result_rows),
        "same_hash_different_result_rows": same_hash_different_result_rows,
        "new_hash_count": len(set(reset_rows_by_hash) - set(default_rows_by_hash)),
        "removed_hash_count": len(set(default_rows_by_hash) - set(reset_rows_by_hash)),
        "ambiguous_shared_hash_count": len(ambiguous_shared_hash_prefixes),
        "ambiguous_shared_hash_prefixes": ambiguous_shared_hash_prefixes,
    }


def summarize_cache_reset_transition(*, label: str, default_order: list[str], reset_order: list[str], default_snapshot: Snapshot | None, reset_pre_snapshot: Snapshot | None, reset_post_snapshot: Snapshot | None, default_revealed_typed_query: list[str] | None = None, reset_revealed_typed_query: list[str] | None = None, reset_typed_row_override: dict[str, Any] | None = None, post_reset_snapshot_includes_qmd_replay_rows: bool = False) -> dict[str, Any]:
    default_typed_rows = default_snapshot.typed_plan_rows() if default_snapshot else []
    reset_typed_rows = reset_post_snapshot.typed_plan_rows() if reset_post_snapshot else []
    effective_reset_typed_rows = [reset_typed_row_override] if reset_typed_row_override else reset_typed_rows
    default_result_digests = llm_cache_result_digests(default_snapshot)
    reset_pre_result_digests = llm_cache_result_digests(reset_pre_snapshot)
    reset_post_result_digests = llm_cache_result_digests(reset_post_snapshot)

    return {
        "run_label": label,
        "default_order": default_order,
        "reset_order": reset_order,
        "order_first_divergence": first_divergence(default_order, reset_order),
        "typed_plan_rows": effective_reset_typed_rows,
        "typed_plan_source": "command-capture" if reset_typed_row_override else "llm-cache-first-row",
        "query_document_signature": (
            effective_reset_typed_rows[0].get("query_signature") if effective_reset_typed_rows else None
        ),
        "default_revealed_typed_query": default_revealed_typed_query or [],
        "revealed_typed_query": reset_revealed_typed_query or [],
        "reset_revealed_typed_query": reset_revealed_typed_query or [],
        "revealed_typed_query_first_divergence": first_divergence(
            default_revealed_typed_query or [],
            reset_revealed_typed_query or [],
        ),
        "typed_plan_comparison": summarize_typed_plan_pair(
            default_typed_rows[0] if default_typed_rows else None,
            effective_reset_typed_rows[0] if effective_reset_typed_rows else None,
        ),
        "llm_cache_preserved_input_comparison": summarize_llm_cache_preserved_input_snapshot_pair(
            default_snapshot,
            reset_post_snapshot,
        ),
        "llm_cache_column_inventory_comparison": summarize_llm_cache_column_inventory_snapshot_pair(
            default_snapshot,
            reset_post_snapshot,
        ),
        "typed_plan_signature_first_divergence": first_divergence(
            default_typed_rows[0]["query_signature"] if default_typed_rows else [],
            effective_reset_typed_rows[0]["query_signature"] if effective_reset_typed_rows else [],
        ),
        "llm_cache_row_counts": {
            "after_default_query": len(default_snapshot.llm_cache_rows) if default_snapshot else 0,
            "after_reset_before_query": len(reset_pre_snapshot.llm_cache_rows) if reset_pre_snapshot else 0,
            "after_reset_query": len(reset_post_snapshot.llm_cache_rows) if reset_post_snapshot else 0,
        },
        "llm_cache_result_delta": {
            "removed_after_reset": len(default_result_digests - reset_pre_result_digests),
            "new_after_reset_post_snapshot": len(reset_post_result_digests - reset_pre_result_digests),
        },
        "llm_cache_hash_reuse": summarize_llm_cache_hash_reuse(
            default_snapshot,
            reset_post_snapshot,
        ),
        "post_reset_snapshot_includes_qmd_replay_rows": post_reset_snapshot_includes_qmd_replay_rows,
        "canonical_manifest_structure_relation": relation(
            default_snapshot.canonical_qmd_home_manifest_structure() if default_snapshot else None,
            reset_post_snapshot.canonical_qmd_home_manifest_structure() if reset_post_snapshot else None,
        ),
        "canonical_manifest_content_relation": relation(
            default_snapshot.canonical_qmd_home_manifest_content() if default_snapshot else None,
            reset_post_snapshot.canonical_qmd_home_manifest_content() if reset_post_snapshot else None,
        ),
        "canonical_manifest_content_diff_paths": differing_paths(
            default_snapshot.canonical_qmd_home_manifest_content() if default_snapshot else [],
            reset_post_snapshot.canonical_qmd_home_manifest_content() if reset_post_snapshot else [],
        ),
        "canonical_workspace_manifest_structure_relation": relation(
            default_snapshot.canonical_workspace_manifest_structure() if default_snapshot else None,
            reset_post_snapshot.canonical_workspace_manifest_structure() if reset_post_snapshot else None,
        ),
        "canonical_workspace_manifest_content_relation": relation(
            default_snapshot.canonical_workspace_manifest_content() if default_snapshot else None,
            reset_post_snapshot.canonical_workspace_manifest_content() if reset_post_snapshot else None,
        ),
        "canonical_workspace_manifest_content_diff_paths": differing_paths(
            default_snapshot.canonical_workspace_manifest_content() if default_snapshot else [],
            reset_post_snapshot.canonical_workspace_manifest_content() if reset_post_snapshot else [],
        ),
        "canonical_models_relation": relation(
            default_snapshot.canonical_models_summary() if default_snapshot else None,
            reset_post_snapshot.canonical_models_summary() if reset_post_snapshot else None,
        ),
        "canonical_models_diff_paths": models_entry_diff_paths(
            default_snapshot.canonical_models_summary() if default_snapshot else None,
            reset_post_snapshot.canonical_models_summary() if reset_post_snapshot else None,
        ),
        "canonical_parsed_config_relation": relation(
            default_snapshot.canonical_parsed_config() if default_snapshot else None,
            reset_post_snapshot.canonical_parsed_config() if reset_post_snapshot else None,
        ),
        "canonical_store_collections_relation": relation(
            default_snapshot.canonical_store_collections_rows() if default_snapshot else None,
            reset_post_snapshot.canonical_store_collections_rows() if reset_post_snapshot else None,
        ),
        "canonical_store_config_relation": relation(
            default_snapshot.canonical_store_config_rows() if default_snapshot else None,
            reset_post_snapshot.canonical_store_config_rows() if reset_post_snapshot else None,
        ),
        "store_config_hash_match": reset_post_snapshot.store_config_hash_match() if reset_post_snapshot else None,
    }


def build_report(maintained_dir: pathlib.Path, split_dir: pathlib.Path) -> dict[str, Any]:
    maintained_runs = load_maintained_runs(maintained_dir)
    split = load_split_bundle(split_dir)

    split_order = [normalize_file_label(value) for value in split.summary.get("qmd_order") or []]
    split_smart_query_order = [normalize_file_label(value) for value in split.summary.get("smart_query_order") or []]
    split_smart_query_replay_order = [normalize_file_label(value) for value in split.summary.get("smart_query_replay_order") or []]
    split_replay_order = [normalize_file_label(value) for value in split.summary.get("qmd_replay_order") or []]
    split_reset_order = [normalize_file_label(value) for value in split.summary.get("qmd_after_llm_cache_reset_order") or []]
    split_revealed_typed_query = [
        line.strip()
        for line in str(split.summary.get("revealed_typed_query") or "").splitlines()
        if line.strip()
    ] or read_revealed_typed_query_steps_from_capture_dir(split_dir / "qmd")
    split_revealed_hyde_text = revealed_hyde_text_from_prelude(
        [str(value) for value in (split.summary.get("qmd_expansion_prelude") or [])]
    ) or read_revealed_hyde_text_from_capture_dir(split_dir / "qmd")
    split_signature = normalize_expansion_signature(split.summary.get("qmd_expansion_prelude") or [])
    split_typed_rows = split.post_snapshot.typed_plan_rows()
    split_reset_prelude = parse_qmd_expansion_prelude(
        read_text_if_exists(split_dir / "qmd-after-llm-cache-reset" / "stderr.txt")
    )
    if not split_reset_prelude:
        split_reset_prelude = parse_qmd_expansion_prelude(
            read_text_if_exists(split_dir / "qmd-after-llm-cache-reset" / "stdout.txt")
        )
    split_reset_typed_row = typed_plan_row_from_prelude(split_reset_prelude)
    split_reset_revealed_typed_query = revealed_typed_query_steps_from_prelude(split_reset_prelude)
    split_reset_revealed_hyde_text = revealed_hyde_text_from_prelude(split_reset_prelude)
    split_cache_reset = summarize_cache_reset_transition(
        label="split",
        default_order=split_order,
        reset_order=split_reset_order,
        default_snapshot=split.post_snapshot,
        reset_pre_snapshot=split.reset_pre_snapshot,
        reset_post_snapshot=split.reset_post_snapshot,
        default_revealed_typed_query=split_revealed_typed_query,
        reset_revealed_typed_query=split_reset_revealed_typed_query,
        reset_typed_row_override=split_reset_typed_row,
        post_reset_snapshot_includes_qmd_replay_rows=True,
    )
    split_cache_reset["reset_revealed_hyde_text"] = split_reset_revealed_hyde_text
    split_cache_reset["canonical_command_context_digest"] = digest_value(
        canonical_command_context(split.reset_post_snapshot or split.post_snapshot, split.reset_qmd_command)
    )
    split_cache_reset["semantic_command_context_digest"] = digest_value(
        semantic_command_context(split.reset_post_snapshot or split.post_snapshot, split.reset_qmd_command)
    )
    maintained_cache_reset_runs = [
        summarize_cache_reset_transition(
            label=run.run_label,
            default_order=[str(value) for value in run.record.get("normalized_files") or []],
            reset_order=[str(value) for value in (run.reset_record or {}).get("normalized_files") or []],
            default_snapshot=run.post_snapshot,
            reset_pre_snapshot=run.reset_pre_snapshot,
            reset_post_snapshot=run.reset_post_snapshot,
            default_revealed_typed_query=run.revealed_typed_query_steps,
            reset_revealed_typed_query=run.reset_revealed_typed_query_steps,
        )
        for run in maintained_runs
        if run.reset_record is not None and run.reset_post_snapshot is not None
    ]
    cache_reset_order_family = summarize_split_value_against_maintained_families(
        split_cache_reset.get("reset_order") or [],
        maintained_cache_reset_runs,
        family_prefix="reset-order-family",
        value_getter=lambda run: run.get("reset_order") or [],
        preview_getter=lambda value: ", ".join(str(item) for item in value) or "<none>",
    )
    cache_reset_typed_plan_family = summarize_split_value_against_maintained_families(
        typed_plan_signature_from_run(split_cache_reset),
        maintained_cache_reset_runs,
        family_prefix="reset-typed-plan-signature-family",
        value_getter=typed_plan_signature_from_run,
        preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
    )
    cache_reset_typed_plan_non_hyde_query_family = summarize_split_value_against_maintained_families(
        typed_plan_non_hyde_query_from_run(split_cache_reset),
        maintained_cache_reset_runs,
        family_prefix="reset-typed-plan-non-hyde-query-family",
        value_getter=typed_plan_non_hyde_query_from_run,
        preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
    )
    cache_reset_typed_plan_non_hyde_query_best_match = summarize_split_sequence_against_maintained_runs(
        typed_plan_non_hyde_query_from_run(split_cache_reset),
        maintained_cache_reset_runs,
        value_getter=typed_plan_non_hyde_query_from_run,
    )
    cache_reset_typed_plan_first_non_hyde_query_family = summarize_split_value_against_maintained_families(
        typed_plan_first_non_hyde_query_from_run(split_cache_reset),
        maintained_cache_reset_runs,
        family_prefix="reset-typed-plan-first-non-hyde-query-family",
        value_getter=typed_plan_first_non_hyde_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    cache_reset_typed_plan_second_non_hyde_query_family = summarize_split_value_against_maintained_families(
        typed_plan_second_non_hyde_query_from_run(split_cache_reset),
        maintained_cache_reset_runs,
        family_prefix="reset-typed-plan-second-non-hyde-query-family",
        value_getter=typed_plan_second_non_hyde_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    cache_reset_typed_plan_third_non_hyde_query_family = summarize_split_value_against_maintained_families(
        typed_plan_third_non_hyde_query_from_run(split_cache_reset),
        maintained_cache_reset_runs,
        family_prefix="reset-typed-plan-third-non-hyde-query-family",
        value_getter=typed_plan_third_non_hyde_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    cache_reset_typed_plan_fourth_non_hyde_query_family = summarize_split_value_against_maintained_families(
        typed_plan_fourth_non_hyde_query_from_run(split_cache_reset),
        maintained_cache_reset_runs,
        family_prefix="reset-typed-plan-fourth-non-hyde-query-family",
        value_getter=typed_plan_fourth_non_hyde_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    cache_reset_typed_plan_hyde_text_family = summarize_split_value_against_maintained_families(
        typed_plan_hyde_text_from_run(split_cache_reset),
        maintained_cache_reset_runs,
        family_prefix="reset-typed-plan-hyde-text-family",
        value_getter=typed_plan_hyde_text_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    cache_reset_typed_plan_second_non_hyde_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [typed_plan_second_non_hyde_query_from_run(split_cache_reset)] if value is not None],
        maintained_cache_reset_runs,
        value_getter=lambda run: [value for value in [typed_plan_second_non_hyde_query_from_run(run)] if value is not None],
    )
    cache_reset_typed_plan_third_non_hyde_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [typed_plan_third_non_hyde_query_from_run(split_cache_reset)] if value is not None],
        maintained_cache_reset_runs,
        value_getter=lambda run: [value for value in [typed_plan_third_non_hyde_query_from_run(run)] if value is not None],
    )
    cache_reset_typed_plan_fourth_non_hyde_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [typed_plan_fourth_non_hyde_query_from_run(split_cache_reset)] if value is not None],
        maintained_cache_reset_runs,
        value_getter=lambda run: [value for value in [typed_plan_fourth_non_hyde_query_from_run(run)] if value is not None],
    )
    cache_reset_typed_plan_hyde_text_best_match = summarize_split_text_against_maintained_runs(
        typed_plan_hyde_text_from_run(split_cache_reset),
        maintained_cache_reset_runs,
        value_getter=typed_plan_hyde_text_from_run,
    )
    cache_reset_typed_plan_first_non_hyde_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [typed_plan_first_non_hyde_query_from_run(split_cache_reset)] if value is not None],
        maintained_cache_reset_runs,
        value_getter=lambda run: [value for value in [typed_plan_first_non_hyde_query_from_run(run)] if value is not None],
    )
    cache_reset_revealed_typed_query_family = summarize_split_value_against_maintained_families(
        split_cache_reset.get("reset_revealed_typed_query") or [],
        maintained_cache_reset_runs,
        family_prefix="reset-revealed-typed-query-family",
        value_getter=revealed_typed_query_from_run,
        preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
    )
    cache_reset_revealed_first_typed_query_family = summarize_split_value_against_maintained_families(
        revealed_first_typed_query_from_run({"revealed_typed_query": split_cache_reset.get("reset_revealed_typed_query") or []}),
        maintained_cache_reset_runs,
        family_prefix="reset-revealed-first-typed-query-family",
        value_getter=revealed_first_typed_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    cache_reset_revealed_second_typed_query_family = summarize_split_value_against_maintained_families(
        revealed_second_typed_query_from_run({"revealed_typed_query": split_cache_reset.get("reset_revealed_typed_query") or []}),
        maintained_cache_reset_runs,
        family_prefix="reset-revealed-second-typed-query-family",
        value_getter=revealed_second_typed_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    cache_reset_revealed_third_typed_query_family = summarize_split_value_against_maintained_families(
        revealed_third_typed_query_from_run({"revealed_typed_query": split_cache_reset.get("reset_revealed_typed_query") or []}),
        maintained_cache_reset_runs,
        family_prefix="reset-revealed-third-typed-query-family",
        value_getter=revealed_third_typed_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    cache_reset_revealed_fourth_typed_query_family = summarize_split_value_against_maintained_families(
        revealed_fourth_typed_query_from_run({"revealed_typed_query": split_cache_reset.get("reset_revealed_typed_query") or []}),
        maintained_cache_reset_runs,
        family_prefix="reset-revealed-fourth-typed-query-family",
        value_getter=revealed_fourth_typed_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    cache_reset_revealed_typed_query_best_match = summarize_split_sequence_against_maintained_runs(
        split_cache_reset.get("reset_revealed_typed_query") or [],
        maintained_cache_reset_runs,
        value_getter=revealed_typed_query_from_run,
    )
    cache_reset_revealed_first_typed_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [revealed_first_typed_query_from_run({"revealed_typed_query": split_cache_reset.get("reset_revealed_typed_query") or []})] if value is not None],
        maintained_cache_reset_runs,
        value_getter=lambda run: [value for value in [revealed_first_typed_query_from_run(run)] if value is not None],
    )
    cache_reset_revealed_second_typed_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [revealed_second_typed_query_from_run({"revealed_typed_query": split_cache_reset.get("reset_revealed_typed_query") or []})] if value is not None],
        maintained_cache_reset_runs,
        value_getter=lambda run: [value for value in [revealed_second_typed_query_from_run(run)] if value is not None],
    )
    cache_reset_revealed_third_typed_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [revealed_third_typed_query_from_run({"revealed_typed_query": split_cache_reset.get("reset_revealed_typed_query") or []})] if value is not None],
        maintained_cache_reset_runs,
        value_getter=lambda run: [value for value in [revealed_third_typed_query_from_run(run)] if value is not None],
    )
    cache_reset_revealed_fourth_typed_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [revealed_fourth_typed_query_from_run({"revealed_typed_query": split_cache_reset.get("reset_revealed_typed_query") or []})] if value is not None],
        maintained_cache_reset_runs,
        value_getter=lambda run: [value for value in [revealed_fourth_typed_query_from_run(run)] if value is not None],
    )
    cache_reset_revealed_hyde_text_family = summarize_split_value_against_maintained_families(
        split_cache_reset.get("reset_revealed_hyde_text"),
        maintained_cache_reset_runs,
        family_prefix="reset-revealed-hyde-text-family",
        value_getter=revealed_hyde_text_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    cache_reset_revealed_hyde_text_best_match = summarize_split_text_against_maintained_runs(
        split_cache_reset.get("reset_revealed_hyde_text"),
        maintained_cache_reset_runs,
        value_getter=revealed_hyde_text_from_run,
    )
    for run, summary in zip(
        [run for run in maintained_runs if run.reset_record is not None and run.reset_post_snapshot is not None],
        maintained_cache_reset_runs,
        strict=False,
    ):
        run_reset_command_context = canonical_command_context(run.reset_post_snapshot, run.reset_record)
        split_reset_command_context = canonical_command_context(split.reset_post_snapshot or split.post_snapshot, split.reset_qmd_command)
        run_reset_semantic_command_context = semantic_command_context(run.reset_post_snapshot, run.reset_record)
        split_reset_semantic_command_context = semantic_command_context(split.reset_post_snapshot or split.post_snapshot, split.reset_qmd_command)
        summary["canonical_command_context_relation"] = relation(
            run_reset_command_context,
            split_reset_command_context,
        )
        summary["canonical_command_context_diff_paths"] = differing_value_paths(
            run_reset_command_context,
            split_reset_command_context,
        )
        summary["semantic_command_context_relation"] = relation(
            run_reset_semantic_command_context,
            split_reset_semantic_command_context,
        )
        summary["semantic_command_context_diff_paths"] = differing_value_paths(
            run_reset_semantic_command_context,
            split_reset_semantic_command_context,
        )
        summary["semantic_command_context_normalizes_canonical_diff"] = bool(
            summary["canonical_command_context_relation"] == "different"
            and summary["semantic_command_context_relation"] == "same"
        )
        summary["reset_revealed_hyde_text"] = run.reset_revealed_hyde_text
        summary["reset_revealed_hyde_text_relation"] = relation(
            run.reset_revealed_hyde_text,
            split_reset_revealed_hyde_text,
        )

    run_reports = [summarize_run_against_split(run, split) for run in maintained_runs]
    best_order_match = max(run_reports, key=lambda item: item["order_match_prefix"], default=None)
    best_signature_match = min(
        run_reports,
        key=lambda item: (
            0 if item["expansion_signature_first_divergence"] == "none" else 1,
            item["expansion_signature_first_divergence"],
        ),
        default=None,
    )
    best_typed_plan_match = min(
        run_reports,
        key=lambda item: (
            0 if item["typed_plan_signature_first_divergence"] == "none" else 1,
            item["typed_plan_signature_first_divergence"],
        ),
        default=None,
    )

    exact_order_match = next((item for item in run_reports if item["order_first_divergence"] == "none"), None)
    exact_signature_match = next((item for item in run_reports if item["expansion_signature_first_divergence"] == "none"), None)
    exact_typed_plan_match = next((item for item in run_reports if item["typed_plan_signature_first_divergence"] == "none"), None)
    split_typed_plan_non_hyde_query_family = summarize_split_value_against_maintained_families(
        typed_plan_non_hyde_query_from_run({"typed_plan_rows": split_typed_rows}),
        run_reports,
        family_prefix="typed-plan-non-hyde-query-family",
        value_getter=typed_plan_non_hyde_query_from_run,
        preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
    )
    split_typed_plan_non_hyde_query_best_match = summarize_split_sequence_against_maintained_runs(
        typed_plan_non_hyde_query_from_run({"typed_plan_rows": split_typed_rows}),
        run_reports,
        value_getter=typed_plan_non_hyde_query_from_run,
    )
    split_typed_plan_first_non_hyde_query_family = summarize_split_value_against_maintained_families(
        typed_plan_first_non_hyde_query_from_run({"typed_plan_rows": split_typed_rows}),
        run_reports,
        family_prefix="typed-plan-first-non-hyde-query-family",
        value_getter=typed_plan_first_non_hyde_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_typed_plan_second_non_hyde_query_family = summarize_split_value_against_maintained_families(
        typed_plan_second_non_hyde_query_from_run({"typed_plan_rows": split_typed_rows}),
        run_reports,
        family_prefix="typed-plan-second-non-hyde-query-family",
        value_getter=typed_plan_second_non_hyde_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_typed_plan_third_non_hyde_query_family = summarize_split_value_against_maintained_families(
        typed_plan_third_non_hyde_query_from_run({"typed_plan_rows": split_typed_rows}),
        run_reports,
        family_prefix="typed-plan-third-non-hyde-query-family",
        value_getter=typed_plan_third_non_hyde_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_typed_plan_fourth_non_hyde_query_family = summarize_split_value_against_maintained_families(
        typed_plan_fourth_non_hyde_query_from_run({"typed_plan_rows": split_typed_rows}),
        run_reports,
        family_prefix="typed-plan-fourth-non-hyde-query-family",
        value_getter=typed_plan_fourth_non_hyde_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_typed_plan_hyde_text_family = summarize_split_value_against_maintained_families(
        typed_plan_hyde_text_from_run({"typed_plan_rows": split_typed_rows}),
        run_reports,
        family_prefix="typed-plan-hyde-text-family",
        value_getter=typed_plan_hyde_text_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_typed_plan_second_non_hyde_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [typed_plan_second_non_hyde_query_from_run({"typed_plan_rows": split_typed_rows})] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [typed_plan_second_non_hyde_query_from_run(run)] if value is not None],
    )
    split_typed_plan_third_non_hyde_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [typed_plan_third_non_hyde_query_from_run({"typed_plan_rows": split_typed_rows})] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [typed_plan_third_non_hyde_query_from_run(run)] if value is not None],
    )
    split_typed_plan_fourth_non_hyde_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [typed_plan_fourth_non_hyde_query_from_run({"typed_plan_rows": split_typed_rows})] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [typed_plan_fourth_non_hyde_query_from_run(run)] if value is not None],
    )
    split_typed_plan_hyde_text_best_match = summarize_split_text_against_maintained_runs(
        typed_plan_hyde_text_from_run({"typed_plan_rows": split_typed_rows}),
        run_reports,
        value_getter=typed_plan_hyde_text_from_run,
    )
    split_typed_plan_first_non_hyde_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [typed_plan_first_non_hyde_query_from_run({"typed_plan_rows": split_typed_rows})] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [typed_plan_first_non_hyde_query_from_run(run)] if value is not None],
    )
    split_revealed_typed_query_family = summarize_split_value_against_maintained_families(
        split_revealed_typed_query,
        run_reports,
        family_prefix="revealed-typed-query-family",
        value_getter=revealed_typed_query_from_run,
        preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
    )
    split_revealed_first_typed_query_family = summarize_split_value_against_maintained_families(
        revealed_first_typed_query_from_run({"revealed_typed_query": split_revealed_typed_query}),
        run_reports,
        family_prefix="revealed-first-typed-query-family",
        value_getter=revealed_first_typed_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_revealed_second_typed_query_family = summarize_split_value_against_maintained_families(
        revealed_second_typed_query_from_run({"revealed_typed_query": split_revealed_typed_query}),
        run_reports,
        family_prefix="revealed-second-typed-query-family",
        value_getter=revealed_second_typed_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_revealed_third_typed_query_family = summarize_split_value_against_maintained_families(
        revealed_third_typed_query_from_run({"revealed_typed_query": split_revealed_typed_query}),
        run_reports,
        family_prefix="revealed-third-typed-query-family",
        value_getter=revealed_third_typed_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_revealed_fourth_typed_query_family = summarize_split_value_against_maintained_families(
        revealed_fourth_typed_query_from_run({"revealed_typed_query": split_revealed_typed_query}),
        run_reports,
        family_prefix="revealed-fourth-typed-query-family",
        value_getter=revealed_fourth_typed_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_revealed_typed_query_best_match = summarize_split_sequence_against_maintained_runs(
        split_revealed_typed_query,
        run_reports,
        value_getter=revealed_typed_query_from_run,
    )
    split_revealed_first_typed_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [revealed_first_typed_query_from_run({"revealed_typed_query": split_revealed_typed_query})] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [revealed_first_typed_query_from_run(run)] if value is not None],
    )
    split_revealed_second_typed_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [revealed_second_typed_query_from_run({"revealed_typed_query": split_revealed_typed_query})] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [revealed_second_typed_query_from_run(run)] if value is not None],
    )
    split_revealed_third_typed_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [revealed_third_typed_query_from_run({"revealed_typed_query": split_revealed_typed_query})] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [revealed_third_typed_query_from_run(run)] if value is not None],
    )
    split_revealed_fourth_typed_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [revealed_fourth_typed_query_from_run({"revealed_typed_query": split_revealed_typed_query})] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [revealed_fourth_typed_query_from_run(run)] if value is not None],
    )
    split_revealed_hyde_text_family = summarize_split_value_against_maintained_families(
        split_revealed_hyde_text,
        run_reports,
        family_prefix="revealed-hyde-text-family",
        value_getter=revealed_hyde_text_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_query_document_source = replay_query_source_from_record(split.summary) or replay_query_source_from_record(split.qmd_command)
    split_query_document_signature = query_document_signature_from_run(split.summary)
    split_query_document_source_family = summarize_split_value_against_maintained_families(
        split_query_document_source,
        run_reports,
        family_prefix="query-document-source-family",
        value_getter=lambda run: run.get("query_document_source"),
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_query_document_signature_family = summarize_split_value_against_maintained_families(
        split_query_document_signature,
        run_reports,
        family_prefix="query-document-signature-family",
        value_getter=query_document_signature_from_run,
        preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
    )
    split_query_document_first_query_family = summarize_split_value_against_maintained_families(
        query_document_first_query_from_run(split.summary),
        run_reports,
        family_prefix="query-document-first-query-family",
        value_getter=query_document_first_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_query_document_second_query_family = summarize_split_value_against_maintained_families(
        query_document_second_query_from_run(split.summary),
        run_reports,
        family_prefix="query-document-second-query-family",
        value_getter=query_document_second_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_query_document_third_query_family = summarize_split_value_against_maintained_families(
        query_document_third_query_from_run(split.summary),
        run_reports,
        family_prefix="query-document-third-query-family",
        value_getter=query_document_third_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_query_document_fourth_query_family = summarize_split_value_against_maintained_families(
        query_document_fourth_query_from_run(split.summary),
        run_reports,
        family_prefix="query-document-fourth-query-family",
        value_getter=query_document_fourth_query_from_run,
        preview_getter=lambda value: preview_text(value) or "<none>",
    )
    split_query_document_signature_best_match = summarize_split_sequence_against_maintained_runs(
        split_query_document_signature,
        run_reports,
        value_getter=query_document_signature_from_run,
    )
    split_query_document_first_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [query_document_first_query_from_run(split.summary)] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [query_document_first_query_from_run(run)] if value is not None],
    )
    split_query_document_second_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [query_document_second_query_from_run(split.summary)] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [query_document_second_query_from_run(run)] if value is not None],
    )
    split_query_document_third_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [query_document_third_query_from_run(split.summary)] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [query_document_third_query_from_run(run)] if value is not None],
    )
    split_query_document_fourth_query_best_match = summarize_split_sequence_against_maintained_runs(
        [value for value in [query_document_fourth_query_from_run(split.summary)] if value is not None],
        run_reports,
        value_getter=lambda run: [value for value in [query_document_fourth_query_from_run(run)] if value is not None],
    )
    split_revealed_hyde_text_best_match = summarize_split_text_against_maintained_runs(
        split_revealed_hyde_text,
        run_reports,
        value_getter=revealed_hyde_text_from_run,
    )
    maintained_families = {
        "order": summarize_value_families(
            run_reports,
            family_prefix="order-family",
            value_getter=lambda run: run.get("order") or [],
            preview_getter=lambda value: ", ".join(str(item) for item in value) or "<none>",
        ),
        "expansion_signature": summarize_value_families(
            run_reports,
            family_prefix="expansion-signature-family",
            value_getter=lambda run: run.get("expansion_signature") or [],
            preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
        ),
        "typed_plan_signature": summarize_value_families(
            run_reports,
            family_prefix="typed-plan-signature-family",
            value_getter=typed_plan_signature_from_run,
            preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
        ),
        "typed_plan_non_hyde_query": summarize_value_families(
            run_reports,
            family_prefix="typed-plan-non-hyde-query-family",
            value_getter=typed_plan_non_hyde_query_from_run,
            preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
        ),
        "typed_plan_first_non_hyde_query": summarize_value_families(
            run_reports,
            family_prefix="typed-plan-first-non-hyde-query-family",
            value_getter=typed_plan_first_non_hyde_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "typed_plan_second_non_hyde_query": summarize_value_families(
            run_reports,
            family_prefix="typed-plan-second-non-hyde-query-family",
            value_getter=typed_plan_second_non_hyde_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "typed_plan_third_non_hyde_query": summarize_value_families(
            run_reports,
            family_prefix="typed-plan-third-non-hyde-query-family",
            value_getter=typed_plan_third_non_hyde_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "typed_plan_fourth_non_hyde_query": summarize_value_families(
            run_reports,
            family_prefix="typed-plan-fourth-non-hyde-query-family",
            value_getter=typed_plan_fourth_non_hyde_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "typed_plan_hyde_text": summarize_value_families(
            run_reports,
            family_prefix="typed-plan-hyde-text-family",
            value_getter=typed_plan_hyde_text_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "revealed_typed_query": summarize_value_families(
            run_reports,
            family_prefix="revealed-typed-query-family",
            value_getter=revealed_typed_query_from_run,
            preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
        ),
        "revealed_first_typed_query": summarize_value_families(
            run_reports,
            family_prefix="revealed-first-typed-query-family",
            value_getter=revealed_first_typed_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "revealed_second_typed_query": summarize_value_families(
            run_reports,
            family_prefix="revealed-second-typed-query-family",
            value_getter=revealed_second_typed_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "revealed_third_typed_query": summarize_value_families(
            run_reports,
            family_prefix="revealed-third-typed-query-family",
            value_getter=revealed_third_typed_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "revealed_fourth_typed_query": summarize_value_families(
            run_reports,
            family_prefix="revealed-fourth-typed-query-family",
            value_getter=revealed_fourth_typed_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "revealed_hyde_text": summarize_value_families(
            run_reports,
            family_prefix="revealed-hyde-text-family",
            value_getter=revealed_hyde_text_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "query_document_source": summarize_value_families(
            run_reports,
            family_prefix="query-document-source-family",
            value_getter=lambda run: run.get("query_document_source"),
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "query_document_signature": summarize_value_families(
            run_reports,
            family_prefix="query-document-signature-family",
            value_getter=query_document_signature_from_run,
            preview_getter=lambda value: " | ".join(str(item) for item in value) or "<none>",
        ),
        "query_document_first_query": summarize_value_families(
            run_reports,
            family_prefix="query-document-first-query-family",
            value_getter=query_document_first_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "query_document_second_query": summarize_value_families(
            run_reports,
            family_prefix="query-document-second-query-family",
            value_getter=query_document_second_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "query_document_third_query": summarize_value_families(
            run_reports,
            family_prefix="query-document-third-query-family",
            value_getter=query_document_third_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
        "query_document_fourth_query": summarize_value_families(
            run_reports,
            family_prefix="query-document-fourth-query-family",
            value_getter=query_document_fourth_query_from_run,
            preview_getter=lambda value: preview_text(value) or "<none>",
        ),
    }
    pre_manifest_content_family = annotate_relation_family_with_maintained_families(
        summarize_relation_family(
            run_reports,
            relation_key="canonical_pre_manifest_content_relation",
            diff_paths_key="canonical_pre_manifest_content_diff_paths",
        ),
        maintained_families=maintained_families,
    )
    post_manifest_content_family = annotate_relation_family_with_maintained_families(
        summarize_relation_family(
            run_reports,
            relation_key="canonical_post_manifest_content_relation",
            diff_paths_key="canonical_post_manifest_content_diff_paths",
        ),
        maintained_families=maintained_families,
    )
    pre_workspace_manifest_content_family = annotate_relation_family_with_maintained_families(
        summarize_relation_family(
            run_reports,
            relation_key="canonical_pre_workspace_manifest_content_relation",
            diff_paths_key="canonical_pre_workspace_manifest_content_diff_paths",
        ),
        maintained_families=maintained_families,
    )
    post_workspace_manifest_content_family = annotate_relation_family_with_maintained_families(
        summarize_relation_family(
            run_reports,
            relation_key="canonical_post_workspace_manifest_content_relation",
            diff_paths_key="canonical_post_workspace_manifest_content_diff_paths",
        ),
        maintained_families=maintained_families,
    )
    pre_models_family = annotate_relation_family_with_maintained_families(
        summarize_relation_family(
            run_reports,
            relation_key="canonical_pre_models_relation",
            diff_paths_key="canonical_pre_models_diff_paths",
        ),
        maintained_families=maintained_families,
    )
    post_models_family = annotate_relation_family_with_maintained_families(
        summarize_relation_family(
            run_reports,
            relation_key="canonical_post_models_relation",
            diff_paths_key="canonical_post_models_diff_paths",
        ),
        maintained_families=maintained_families,
    )
    pre_vector_index_semantics_family = annotate_relation_family_with_maintained_families(
        summarize_relation_family(
        run_reports,
        relation_key="canonical_pre_vector_index_semantics_relation",
        diff_paths_key="canonical_pre_vector_index_semantics_diff_paths",
        ),
        maintained_families=maintained_families,
    )
    post_vector_index_semantics_family = annotate_relation_family_with_maintained_families(
        summarize_relation_family(
        run_reports,
        relation_key="canonical_post_vector_index_semantics_relation",
        diff_paths_key="canonical_post_vector_index_semantics_diff_paths",
        ),
        maintained_families=maintained_families,
    )
    semantic_command_context_family = annotate_relation_family_with_maintained_families(
        summarize_relation_family(
            run_reports,
            relation_key="semantic_command_context_relation",
            diff_paths_key="semantic_command_context_diff_paths",
        ),
        maintained_families=maintained_families,
    )
    split_semantic_command_context = semantic_command_context(split.post_snapshot, split.qmd_command)
    semantic_command_context_focus_paths = summarize_semantic_command_context_focus_paths(
        split_semantic_command_context,
        run_reports,
    )
    maintained_default_control_focus_paths = summarize_maintained_default_control_focus_paths(
        load_maintained_default_control_runs(maintained_dir)
    )

    report = {
        "maintained_report_dir": str(maintained_dir),
        "split_bundle_dir": str(split_dir),
        "split": {
            "summary_path": str(split.summary_path),
            "order": split_order,
            "smart_query_order": split_smart_query_order,
            "smart_query_replay_order": split_smart_query_replay_order,
            "replay_order": split_replay_order,
            "order_vs_smart_query_first_divergence": first_divergence(split_order, split_smart_query_order),
            "order_vs_replay_first_divergence": first_divergence(split_order, split_replay_order),
            "replay_vs_smart_query_replay_first_divergence": first_divergence(split_replay_order, split_smart_query_replay_order),
            "replay_vs_smart_query_replay_shared_prefix_length": shared_prefix_length(split_replay_order, split_smart_query_replay_order),
            "query_count": split.summary.get("qmd_structured_query_count"),
            "expansion_signature": split_signature,
            "query_document_source": split_query_document_source,
            "query_document_signature": split_query_document_signature,
            "revealed_typed_query": split_revealed_typed_query,
            "revealed_hyde_text": split_revealed_hyde_text,
            "revealed_typed_query_signature": normalize_expansion_signature(split_revealed_typed_query),
            "typed_plan_rows": split_typed_rows,
            "llm_cache_preserved_input_inventory": summarize_llm_cache_preserved_input_snapshot(
                split.post_snapshot,
            ),
            "store_config_hash_match": split.post_snapshot.store_config_hash_match(),
            "canonical_pre_workspace_digest": digest_value(split.pre_snapshot.canonical_workspace_summary()),
            "canonical_post_workspace_digest": digest_value(split.post_snapshot.canonical_workspace_summary()),
            "canonical_pre_workspace_manifest_structure_digest": digest_value(split.pre_snapshot.canonical_workspace_manifest_structure()),
            "canonical_post_workspace_manifest_structure_digest": digest_value(split.post_snapshot.canonical_workspace_manifest_structure()),
            "canonical_pre_workspace_manifest_content_digest": digest_value(split.pre_snapshot.canonical_workspace_manifest_content()),
            "canonical_post_workspace_manifest_content_digest": digest_value(split.post_snapshot.canonical_workspace_manifest_content()),
            "canonical_pre_paths_digest": digest_value(split.pre_snapshot.canonical_paths_summary()),
            "canonical_post_paths_digest": digest_value(split.post_snapshot.canonical_paths_summary()),
            "canonical_pre_manifest_structure_digest": digest_value(split.pre_snapshot.canonical_qmd_home_manifest_structure()),
            "canonical_post_manifest_structure_digest": digest_value(split.post_snapshot.canonical_qmd_home_manifest_structure()),
            "canonical_pre_manifest_content_digest": digest_value(split.pre_snapshot.canonical_qmd_home_manifest_content()),
            "canonical_post_manifest_content_digest": digest_value(split.post_snapshot.canonical_qmd_home_manifest_content()),
            "canonical_pre_models_digest": digest_value(split.pre_snapshot.canonical_models_summary()),
            "canonical_post_models_digest": digest_value(split.post_snapshot.canonical_models_summary()),
            "canonical_command_context_digest": digest_value(canonical_command_context(split.post_snapshot, split.qmd_command)),
            "semantic_command_context_digest": digest_value(semantic_command_context(split.post_snapshot, split.qmd_command)),
            "canonical_pre_parsed_config_digest": digest_value(split.pre_snapshot.canonical_parsed_config()),
            "canonical_post_parsed_config_digest": digest_value(split.post_snapshot.canonical_parsed_config()),
            "canonical_pre_store_collections_digest": digest_value(split.pre_snapshot.canonical_store_collections_rows()),
            "canonical_post_store_collections_digest": digest_value(split.post_snapshot.canonical_store_collections_rows()),
            "canonical_post_store_config_digest": digest_value(split.post_snapshot.canonical_store_config_rows()),
        },
        "maintained_runs": run_reports,
        "split_qmd_command_context": {
            "semantic_focus_paths": {
                "runtime_env": {
                    summary.get("path").split(".", 1)[1]: summary.get("status")
                    for summary in semantic_command_context_focus_paths
                    if str(summary.get("path") or "").startswith("runtime_env.")
                }
            }
        },
        "maintained_family_summary": {
            family_name: {
                "families": summary.get("families") or [],
                "run_to_family_id": summary.get("run_to_family_id") or {},
            }
            for family_name, summary in maintained_families.items()
        },
        "best_matches": {
            "order": best_order_match,
            "expansion_signature": best_signature_match,
            "typed_plan_signature": best_typed_plan_match,
            "query_document_signature": split_query_document_signature_best_match.get("best_match"),
            "query_document_first_query": split_query_document_first_query_best_match.get("best_match"),
            "query_document_second_query": split_query_document_second_query_best_match.get("best_match"),
            "query_document_third_query": split_query_document_third_query_best_match.get("best_match"),
            "query_document_fourth_query": split_query_document_fourth_query_best_match.get("best_match"),
            "revealed_first_typed_query": split_revealed_first_typed_query_best_match.get("best_match"),
            "revealed_second_typed_query": split_revealed_second_typed_query_best_match.get("best_match"),
            "revealed_third_typed_query": split_revealed_third_typed_query_best_match.get("best_match"),
            "revealed_fourth_typed_query": split_revealed_fourth_typed_query_best_match.get("best_match"),
            "revealed_typed_query": split_revealed_typed_query_best_match.get("best_match"),
            "revealed_hyde_text": split_revealed_hyde_text_best_match.get("best_match"),
            "typed_plan_non_hyde_query": split_typed_plan_non_hyde_query_best_match.get("best_match"),
            "typed_plan_first_non_hyde_query": split_typed_plan_first_non_hyde_query_best_match.get("best_match"),
            "typed_plan_second_non_hyde_query": split_typed_plan_second_non_hyde_query_best_match.get("best_match"),
            "typed_plan_third_non_hyde_query": split_typed_plan_third_non_hyde_query_best_match.get("best_match"),
            "typed_plan_fourth_non_hyde_query": split_typed_plan_fourth_non_hyde_query_best_match.get("best_match"),
            "typed_plan_hyde_text": split_typed_plan_hyde_text_best_match.get("best_match"),
            "pre_manifest_content": pre_manifest_content_family.get("best_match"),
            "post_manifest_content": post_manifest_content_family.get("best_match"),
            "pre_workspace_manifest_content": pre_workspace_manifest_content_family.get("best_match"),
            "post_workspace_manifest_content": post_workspace_manifest_content_family.get("best_match"),
            "pre_models": pre_models_family.get("best_match"),
            "post_models": post_models_family.get("best_match"),
            "pre_vector_index_semantics": pre_vector_index_semantics_family.get("best_match"),
            "post_vector_index_semantics": post_vector_index_semantics_family.get("best_match"),
            "semantic_command_context": semantic_command_context_family.get("best_match"),
        },
        "exact_matches": {
            "order": exact_order_match,
            "expansion_signature": exact_signature_match,
            "typed_plan_signature": exact_typed_plan_match,
            "query_document_source": split_query_document_source_family.get("exact_match_labels") or None,
            "query_document_signature": split_query_document_signature_family.get("exact_match_labels") or None,
            "query_document_first_query": split_query_document_first_query_family.get("exact_match_labels") or None,
            "query_document_second_query": split_query_document_second_query_family.get("exact_match_labels") or None,
            "query_document_third_query": split_query_document_third_query_family.get("exact_match_labels") or None,
            "query_document_fourth_query": split_query_document_fourth_query_family.get("exact_match_labels") or None,
            "revealed_first_typed_query": split_revealed_first_typed_query_family.get("exact_match_labels") or None,
            "revealed_second_typed_query": split_revealed_second_typed_query_family.get("exact_match_labels") or None,
            "revealed_third_typed_query": split_revealed_third_typed_query_family.get("exact_match_labels") or None,
            "revealed_fourth_typed_query": split_revealed_fourth_typed_query_family.get("exact_match_labels") or None,
            "revealed_typed_query": split_revealed_typed_query_family.get("exact_match_labels") or None,
            "revealed_hyde_text": split_revealed_hyde_text_family.get("exact_match_labels") or None,
            "pre_manifest_content": pre_manifest_content_family.get("exact_match_labels") or None,
            "post_manifest_content": post_manifest_content_family.get("exact_match_labels") or None,
            "pre_workspace_manifest_content": pre_workspace_manifest_content_family.get("exact_match_labels") or None,
            "post_workspace_manifest_content": post_workspace_manifest_content_family.get("exact_match_labels") or None,
            "pre_models": pre_models_family.get("exact_match_labels") or None,
            "post_models": post_models_family.get("exact_match_labels") or None,
            "pre_vector_index_semantics": pre_vector_index_semantics_family.get("exact_match_labels") or None,
            "post_vector_index_semantics": post_vector_index_semantics_family.get("exact_match_labels") or None,
            "semantic_command_context": semantic_command_context_family.get("exact_match_labels") or None,
        },
        "cache_reset": {
            "split": split_cache_reset,
            "maintained_runs": maintained_cache_reset_runs,
            "best_matches": {
                "reset_order": cache_reset_order_family.get("best_match"),
                "reset_typed_plan_signature": cache_reset_typed_plan_family.get("best_match"),
                "reset_typed_plan_non_hyde_query": cache_reset_typed_plan_non_hyde_query_best_match.get("best_match"),
                "reset_typed_plan_first_non_hyde_query": cache_reset_typed_plan_first_non_hyde_query_best_match.get("best_match"),
                "reset_typed_plan_second_non_hyde_query": cache_reset_typed_plan_second_non_hyde_query_best_match.get("best_match"),
                "reset_typed_plan_third_non_hyde_query": cache_reset_typed_plan_third_non_hyde_query_best_match.get("best_match"),
                "reset_typed_plan_fourth_non_hyde_query": cache_reset_typed_plan_fourth_non_hyde_query_best_match.get("best_match"),
                "reset_typed_plan_hyde_text": cache_reset_typed_plan_hyde_text_best_match.get("best_match"),
                "reset_revealed_first_typed_query": cache_reset_revealed_first_typed_query_best_match.get("best_match"),
                "reset_revealed_second_typed_query": cache_reset_revealed_second_typed_query_best_match.get("best_match"),
                "reset_revealed_third_typed_query": cache_reset_revealed_third_typed_query_best_match.get("best_match"),
                "reset_revealed_fourth_typed_query": cache_reset_revealed_fourth_typed_query_best_match.get("best_match"),
                "reset_revealed_typed_query": cache_reset_revealed_typed_query_best_match.get("best_match"),
                "reset_revealed_hyde_text": cache_reset_revealed_hyde_text_best_match.get("best_match"),
            },
            "maintained_family_summary": {
                "reset_order": {
                    "families": (cache_reset_order_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_order_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_typed_plan_signature": {
                    "families": (cache_reset_typed_plan_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_typed_plan_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_typed_plan_non_hyde_query": {
                    "families": (cache_reset_typed_plan_non_hyde_query_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_typed_plan_non_hyde_query_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_typed_plan_first_non_hyde_query": {
                    "families": (cache_reset_typed_plan_first_non_hyde_query_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_typed_plan_first_non_hyde_query_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_typed_plan_second_non_hyde_query": {
                    "families": (cache_reset_typed_plan_second_non_hyde_query_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_typed_plan_second_non_hyde_query_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_typed_plan_third_non_hyde_query": {
                    "families": (cache_reset_typed_plan_third_non_hyde_query_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_typed_plan_third_non_hyde_query_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_typed_plan_fourth_non_hyde_query": {
                    "families": (cache_reset_typed_plan_fourth_non_hyde_query_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_typed_plan_fourth_non_hyde_query_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_typed_plan_hyde_text": {
                    "families": (cache_reset_typed_plan_hyde_text_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_typed_plan_hyde_text_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_revealed_typed_query": {
                    "families": (cache_reset_revealed_typed_query_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_revealed_typed_query_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_revealed_first_typed_query": {
                    "families": (cache_reset_revealed_first_typed_query_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_revealed_first_typed_query_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_revealed_second_typed_query": {
                    "families": (cache_reset_revealed_second_typed_query_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_revealed_second_typed_query_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_revealed_third_typed_query": {
                    "families": (cache_reset_revealed_third_typed_query_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_revealed_third_typed_query_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_revealed_fourth_typed_query": {
                    "families": (cache_reset_revealed_fourth_typed_query_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_revealed_fourth_typed_query_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
                "reset_revealed_hyde_text": {
                    "families": (cache_reset_revealed_hyde_text_family.get("maintained_families") or {}).get("families") or [],
                    "run_to_family_id": (cache_reset_revealed_hyde_text_family.get("maintained_families") or {}).get("run_to_family_id") or {},
                },
            },
            "family_summary": {
                "split_reset_order_matches_any_maintained_run": cache_reset_order_family.get("split_matches_any_maintained_run", False),
                "split_reset_order_exact_match_labels": cache_reset_order_family.get("exact_match_labels"),
                "split_reset_order_exact_family_id": cache_reset_order_family.get("exact_family_id"),
                "split_reset_typed_plan_signature_matches_any_maintained_run": cache_reset_typed_plan_family.get("split_matches_any_maintained_run", False),
                "split_reset_typed_plan_signature_exact_match_labels": cache_reset_typed_plan_family.get("exact_match_labels"),
                "split_reset_typed_plan_signature_exact_family_id": cache_reset_typed_plan_family.get("exact_family_id"),
                "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run": cache_reset_typed_plan_non_hyde_query_family.get("split_matches_any_maintained_run", False),
                "split_reset_typed_plan_non_hyde_query_exact_match_labels": cache_reset_typed_plan_non_hyde_query_family.get("exact_match_labels"),
                "split_reset_typed_plan_non_hyde_query_exact_family_id": cache_reset_typed_plan_non_hyde_query_family.get("exact_family_id"),
                "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run": cache_reset_typed_plan_first_non_hyde_query_family.get("split_matches_any_maintained_run", False),
                "split_reset_typed_plan_first_non_hyde_query_exact_match_labels": cache_reset_typed_plan_first_non_hyde_query_family.get("exact_match_labels"),
                "split_reset_typed_plan_first_non_hyde_query_exact_family_id": cache_reset_typed_plan_first_non_hyde_query_family.get("exact_family_id"),
                "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run": cache_reset_typed_plan_second_non_hyde_query_family.get("split_matches_any_maintained_run", False),
                "split_reset_typed_plan_second_non_hyde_query_exact_match_labels": cache_reset_typed_plan_second_non_hyde_query_family.get("exact_match_labels"),
                "split_reset_typed_plan_second_non_hyde_query_exact_family_id": cache_reset_typed_plan_second_non_hyde_query_family.get("exact_family_id"),
                "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run": cache_reset_typed_plan_third_non_hyde_query_family.get("split_matches_any_maintained_run", False),
                "split_reset_typed_plan_third_non_hyde_query_exact_match_labels": cache_reset_typed_plan_third_non_hyde_query_family.get("exact_match_labels"),
                "split_reset_typed_plan_third_non_hyde_query_exact_family_id": cache_reset_typed_plan_third_non_hyde_query_family.get("exact_family_id"),
                "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": cache_reset_typed_plan_fourth_non_hyde_query_family.get("split_matches_any_maintained_run", False),
                "split_reset_typed_plan_fourth_non_hyde_query_exact_match_labels": cache_reset_typed_plan_fourth_non_hyde_query_family.get("exact_match_labels"),
                "split_reset_typed_plan_fourth_non_hyde_query_exact_family_id": cache_reset_typed_plan_fourth_non_hyde_query_family.get("exact_family_id"),
                "split_reset_typed_plan_hyde_text_matches_any_maintained_run": cache_reset_typed_plan_hyde_text_family.get("split_matches_any_maintained_run", False),
                "split_reset_typed_plan_hyde_text_exact_match_labels": cache_reset_typed_plan_hyde_text_family.get("exact_match_labels"),
                "split_reset_typed_plan_hyde_text_exact_family_id": cache_reset_typed_plan_hyde_text_family.get("exact_family_id"),
                "split_reset_revealed_typed_query_matches_any_maintained_run": cache_reset_revealed_typed_query_family.get("split_matches_any_maintained_run", False),
                "split_reset_revealed_typed_query_exact_match_labels": cache_reset_revealed_typed_query_family.get("exact_match_labels"),
                "split_reset_revealed_typed_query_exact_family_id": cache_reset_revealed_typed_query_family.get("exact_family_id"),
                "split_reset_revealed_first_typed_query_matches_any_maintained_run": cache_reset_revealed_first_typed_query_family.get("split_matches_any_maintained_run", False),
                "split_reset_revealed_first_typed_query_exact_match_labels": cache_reset_revealed_first_typed_query_family.get("exact_match_labels"),
                "split_reset_revealed_first_typed_query_exact_family_id": cache_reset_revealed_first_typed_query_family.get("exact_family_id"),
                "split_reset_revealed_second_typed_query_matches_any_maintained_run": cache_reset_revealed_second_typed_query_family.get("split_matches_any_maintained_run", False),
                "split_reset_revealed_second_typed_query_exact_match_labels": cache_reset_revealed_second_typed_query_family.get("exact_match_labels"),
                "split_reset_revealed_second_typed_query_exact_family_id": cache_reset_revealed_second_typed_query_family.get("exact_family_id"),
                "split_reset_revealed_third_typed_query_matches_any_maintained_run": cache_reset_revealed_third_typed_query_family.get("split_matches_any_maintained_run", False),
                "split_reset_revealed_third_typed_query_exact_match_labels": cache_reset_revealed_third_typed_query_family.get("exact_match_labels"),
                "split_reset_revealed_third_typed_query_exact_family_id": cache_reset_revealed_third_typed_query_family.get("exact_family_id"),
                "split_reset_revealed_fourth_typed_query_matches_any_maintained_run": cache_reset_revealed_fourth_typed_query_family.get("split_matches_any_maintained_run", False),
                "split_reset_revealed_fourth_typed_query_exact_match_labels": cache_reset_revealed_fourth_typed_query_family.get("exact_match_labels"),
                "split_reset_revealed_fourth_typed_query_exact_family_id": cache_reset_revealed_fourth_typed_query_family.get("exact_family_id"),
                "split_reset_revealed_hyde_text_matches_any_maintained_run": cache_reset_revealed_hyde_text_family.get("split_matches_any_maintained_run", False),
                "split_reset_revealed_hyde_text_exact_match_labels": cache_reset_revealed_hyde_text_family.get("exact_match_labels"),
                "split_reset_revealed_hyde_text_exact_family_id": cache_reset_revealed_hyde_text_family.get("exact_family_id"),
            },
        },
        "family_summary": {
            "split_order_matches_any_maintained_run": exact_order_match is not None,
            "split_expansion_signature_matches_any_maintained_run": exact_signature_match is not None,
            "split_typed_plan_signature_matches_any_maintained_run": exact_typed_plan_match is not None,
            "split_query_document_source_matches_any_maintained_run": split_query_document_source_family.get("split_matches_any_maintained_run", False),
            "split_query_document_source_exact_match_labels": split_query_document_source_family.get("exact_match_labels"),
            "split_query_document_source_exact_family_id": split_query_document_source_family.get("exact_family_id"),
            "split_query_document_signature_matches_any_maintained_run": split_query_document_signature_family.get("split_matches_any_maintained_run", False),
            "split_query_document_signature_exact_match_labels": split_query_document_signature_family.get("exact_match_labels"),
            "split_query_document_signature_exact_family_id": split_query_document_signature_family.get("exact_family_id"),
            "split_query_document_first_query_matches_any_maintained_run": split_query_document_first_query_family.get("split_matches_any_maintained_run", False),
            "split_query_document_first_query_exact_match_labels": split_query_document_first_query_family.get("exact_match_labels"),
            "split_query_document_first_query_exact_family_id": split_query_document_first_query_family.get("exact_family_id"),
            "split_query_document_second_query_matches_any_maintained_run": split_query_document_second_query_family.get("split_matches_any_maintained_run", False),
            "split_query_document_second_query_exact_match_labels": split_query_document_second_query_family.get("exact_match_labels"),
            "split_query_document_second_query_exact_family_id": split_query_document_second_query_family.get("exact_family_id"),
            "split_query_document_third_query_matches_any_maintained_run": split_query_document_third_query_family.get("split_matches_any_maintained_run", False),
            "split_query_document_third_query_exact_match_labels": split_query_document_third_query_family.get("exact_match_labels"),
            "split_query_document_third_query_exact_family_id": split_query_document_third_query_family.get("exact_family_id"),
            "split_query_document_fourth_query_matches_any_maintained_run": split_query_document_fourth_query_family.get("split_matches_any_maintained_run", False),
            "split_query_document_fourth_query_exact_match_labels": split_query_document_fourth_query_family.get("exact_match_labels"),
            "split_query_document_fourth_query_exact_family_id": split_query_document_fourth_query_family.get("exact_family_id"),
            "split_revealed_typed_query_matches_any_maintained_run": split_revealed_typed_query_family.get("split_matches_any_maintained_run", False),
            "split_revealed_typed_query_exact_match_labels": split_revealed_typed_query_family.get("exact_match_labels"),
            "split_revealed_typed_query_exact_family_id": split_revealed_typed_query_family.get("exact_family_id"),
            "split_revealed_first_typed_query_matches_any_maintained_run": split_revealed_first_typed_query_family.get("split_matches_any_maintained_run", False),
            "split_revealed_first_typed_query_exact_match_labels": split_revealed_first_typed_query_family.get("exact_match_labels"),
            "split_revealed_first_typed_query_exact_family_id": split_revealed_first_typed_query_family.get("exact_family_id"),
            "split_revealed_second_typed_query_matches_any_maintained_run": split_revealed_second_typed_query_family.get("split_matches_any_maintained_run", False),
            "split_revealed_second_typed_query_exact_match_labels": split_revealed_second_typed_query_family.get("exact_match_labels"),
            "split_revealed_second_typed_query_exact_family_id": split_revealed_second_typed_query_family.get("exact_family_id"),
            "split_revealed_third_typed_query_matches_any_maintained_run": split_revealed_third_typed_query_family.get("split_matches_any_maintained_run", False),
            "split_revealed_third_typed_query_exact_match_labels": split_revealed_third_typed_query_family.get("exact_match_labels"),
            "split_revealed_third_typed_query_exact_family_id": split_revealed_third_typed_query_family.get("exact_family_id"),
            "split_revealed_fourth_typed_query_matches_any_maintained_run": split_revealed_fourth_typed_query_family.get("split_matches_any_maintained_run", False),
            "split_revealed_fourth_typed_query_exact_match_labels": split_revealed_fourth_typed_query_family.get("exact_match_labels"),
            "split_revealed_fourth_typed_query_exact_family_id": split_revealed_fourth_typed_query_family.get("exact_family_id"),
            "split_revealed_hyde_text_matches_any_maintained_run": split_revealed_hyde_text_family.get("split_matches_any_maintained_run", False),
            "split_revealed_hyde_text_exact_match_labels": split_revealed_hyde_text_family.get("exact_match_labels"),
            "split_revealed_hyde_text_exact_family_id": split_revealed_hyde_text_family.get("exact_family_id"),
            "split_typed_plan_non_hyde_query_matches_any_maintained_run": split_typed_plan_non_hyde_query_family.get("split_matches_any_maintained_run", False),
            "split_typed_plan_non_hyde_query_exact_match_labels": split_typed_plan_non_hyde_query_family.get("exact_match_labels"),
            "split_typed_plan_non_hyde_query_exact_family_id": split_typed_plan_non_hyde_query_family.get("exact_family_id"),
            "split_typed_plan_first_non_hyde_query_matches_any_maintained_run": split_typed_plan_first_non_hyde_query_family.get("split_matches_any_maintained_run", False),
            "split_typed_plan_first_non_hyde_query_exact_match_labels": split_typed_plan_first_non_hyde_query_family.get("exact_match_labels"),
            "split_typed_plan_first_non_hyde_query_exact_family_id": split_typed_plan_first_non_hyde_query_family.get("exact_family_id"),
            "split_typed_plan_second_non_hyde_query_matches_any_maintained_run": split_typed_plan_second_non_hyde_query_family.get("split_matches_any_maintained_run", False),
            "split_typed_plan_second_non_hyde_query_exact_match_labels": split_typed_plan_second_non_hyde_query_family.get("exact_match_labels"),
            "split_typed_plan_second_non_hyde_query_exact_family_id": split_typed_plan_second_non_hyde_query_family.get("exact_family_id"),
            "split_typed_plan_third_non_hyde_query_matches_any_maintained_run": split_typed_plan_third_non_hyde_query_family.get("split_matches_any_maintained_run", False),
            "split_typed_plan_third_non_hyde_query_exact_match_labels": split_typed_plan_third_non_hyde_query_family.get("exact_match_labels"),
            "split_typed_plan_third_non_hyde_query_exact_family_id": split_typed_plan_third_non_hyde_query_family.get("exact_family_id"),
            "split_typed_plan_fourth_non_hyde_query_matches_any_maintained_run": split_typed_plan_fourth_non_hyde_query_family.get("split_matches_any_maintained_run", False),
            "split_typed_plan_fourth_non_hyde_query_exact_match_labels": split_typed_plan_fourth_non_hyde_query_family.get("exact_match_labels"),
            "split_typed_plan_fourth_non_hyde_query_exact_family_id": split_typed_plan_fourth_non_hyde_query_family.get("exact_family_id"),
            "split_typed_plan_hyde_text_matches_any_maintained_run": split_typed_plan_hyde_text_family.get("split_matches_any_maintained_run", False),
            "split_typed_plan_hyde_text_exact_match_labels": split_typed_plan_hyde_text_family.get("exact_match_labels"),
            "split_typed_plan_hyde_text_exact_family_id": split_typed_plan_hyde_text_family.get("exact_family_id"),
            "pre_workspace_manifest_content": pre_workspace_manifest_content_family,
            "post_workspace_manifest_content": post_workspace_manifest_content_family,
            "pre_manifest_content": pre_manifest_content_family,
            "post_manifest_content": post_manifest_content_family,
            "pre_models": pre_models_family,
            "post_models": post_models_family,
            "pre_vector_index_semantics": pre_vector_index_semantics_family,
            "post_vector_index_semantics": post_vector_index_semantics_family,
            "semantic_command_context": semantic_command_context_family,
            "semantic_command_context_focus_paths": semantic_command_context_focus_paths,
            "maintained_default_control_focus_paths": maintained_default_control_focus_paths,
        },
    }
    report["branch_selector_summary"] = summarize_branch_selector_best_matches(report)
    return report


def render_llm_cache_row_brief(brief: dict[str, Any]) -> str:
    if not isinstance(brief, dict):
        return "<none>"

    parts = [str(brief.get("kind") or "<none>")]
    query_signature = [str(item) for item in (brief.get("query_signature") or [])]
    if query_signature:
        parts.append("signature=" + " | ".join(query_signature))
    elif brief.get("preview"):
        parts.append(f"preview={brief.get('preview')}")
    preserved_input_columns = [str(item) for item in (brief.get("preserved_input_columns") or [])]
    if preserved_input_columns:
        parts.append("input-columns=" + ",".join(preserved_input_columns))
    preserved_input_kinds = brief.get("preserved_input_kinds") or {}
    if isinstance(preserved_input_kinds, dict) and preserved_input_kinds:
        parts.append(
            "input-kinds="
            + ",".join(f"{key}:{value}" for key, value in sorted((str(key), str(value)) for key, value in preserved_input_kinds.items()))
        )
    if brief.get("rowid") is not None:
        parts.append(f"rowid={brief.get('rowid')}")
    if brief.get("preserved_input_digest_prefix"):
        parts.append(f"input={brief.get('preserved_input_digest_prefix')}")
    if brief.get("result_digest_prefix"):
        parts.append(f"digest={brief.get('result_digest_prefix')}")
    return "; ".join(parts)


def format_relation_best_match(best_match: dict[str, Any] | None) -> str:
    if not isinstance(best_match, dict):
        return "<none>"
    return (
        f"{best_match.get('run_label', '<none>')} "
        f"({best_match.get('relation', '<none>')}; "
        f"diff-paths={best_match.get('diff_path_count', '<none>')}; "
        f"order-family={best_match.get('order_family_id', '<none>')}; "
        f"expansion-family={best_match.get('expansion_signature_family_id', '<none>')}; "
        f"typed-plan-family={best_match.get('typed_plan_signature_family_id', '<none>')})"
    )


def append_relation_family_summary(
    lines: list[str],
    family: dict[str, Any],
    *,
    note_label: str,
    relation_description: str,
    alignment_label: str,
    diff_path_label: str,
) -> None:
    if family.get("all_runs_share_same_relation") and family.get("all_runs_share_same_diff_paths"):
        relation_label = next(iter(family.get("relation_groups") or {}), "<none>")
        lines.append(
            f"{note_label}: every maintained run has the same {relation_description} relation to split ({relation_label}), so this evidence does not currently distinguish maintained families."
        )

    alignment = family.get("maintained_family_alignment") or {}
    if alignment:
        lines.append(
            f"{alignment_label}: "
            + "; ".join(
                f"{label}={render_family_alignment_status(alignment.get(key))}"
                for key, label in (
                    ("order", "final-order"),
                    ("expansion_signature", "expansion-signature"),
                    ("typed_plan_signature", "typed-plan-signature"),
                )
            )
        )

    diff_families = family.get("diff_path_families") or []
    if diff_families:
        lines.append(
            f"{diff_path_label}: "
            + "; ".join(
                f"{entry.get('family_id', '<none>')} [{', '.join(entry.get('run_labels') or []) or '<none>'}]: {', '.join(entry.get('diff_paths') or []) or '<none>'} [order={', '.join(entry.get('order_family_ids') or []) or '<none>'}; expansion={', '.join(entry.get('expansion_signature_family_ids') or []) or '<none>'}; typed-plan={', '.join(entry.get('typed_plan_signature_family_ids') or []) or '<none>'}]"
                for entry in diff_families
            )
        )


def render_semantic_command_context_focus_paths(focus_paths: list[dict[str, Any]]) -> str:
    entries = []
    for entry in focus_paths:
        maintained_families = ((entry.get("maintained_families") or {}).get("families") or [])
        maintained_summary = "; ".join(
            f"{family.get('family_id', '<none>')} [{', '.join(family.get('run_labels') or []) or '<none>'}]: {family.get('value_preview') or '<none>'}"
            for family in maintained_families
        ) or "<none>"
        entries.append(
            f"{entry.get('path', '<none>')}={entry.get('disposition', '<none>')} ({entry.get('status', '<none>')}); "
            f"split={entry.get('split_value_preview', '<none>')}; "
            f"exact-match={'yes' if entry.get('split_matches_any_maintained_run') else 'no'}"
            f" [{', '.join(entry.get('exact_match_labels') or []) or '<none>'}]; "
            f"maintained-families={maintained_summary}"
        )
    return " || ".join(entries) or "<none>"


def render_maintained_default_control_focus_paths(focus_paths: list[dict[str, Any]]) -> str:
    entries = []
    for entry in focus_paths:
        alignment = entry.get("control_family_alignment") or {}
        families = entry.get("families") or []
        family_summary = "; ".join(
            f"{family.get('family_id', '<none>')} [{', '.join(family.get('run_labels') or []) or '<none>'}]: {family.get('value_preview') or '<none>'} ["
            + "; ".join(
                f"{alignment_label}={', '.join(family.get(f'{family_name}_family_ids') or []) or '<none>'}"
                for family_name, alignment_label in MAINTAINED_DEFAULT_CONTROL_TARGET_FAMILIES
            )
            + "]"
            for family in families
        ) or "<none>"
        entries.append(
            f"{entry.get('path', '<none>')}={'same-value' if entry.get('all_controls_share_same_value') else 'maintained-control-partitioning'}; "
            f"alignment="
            + ", ".join(
                f"{alignment_label}={render_family_alignment_status(alignment.get(family_name))}"
                for family_name, alignment_label in MAINTAINED_DEFAULT_CONTROL_TARGET_FAMILIES
            )
            + "; "
            f"families={family_summary}"
        )
    return " || ".join(entries) or "<none>"


def render_llm_cache_hash_reuse_rows(hash_reuse: dict[str, Any]) -> str:
    entries = []
    for row in hash_reuse.get("same_hash_different_result_rows") or []:
        relation_parts = []
        default_brief = row.get("default") or {}
        reset_brief = row.get("reset") or {}
        input_capture_state = render_preserved_input_capture_state(
            row.get("preserved_input_capture"),
            left_key="default",
            right_key="reset",
            left_label="default",
            right_label="reset",
        )
        relation_parts.append(f"input-capture={input_capture_state}")
        if input_capture_state != "missing-both" and row.get("preserved_input_digest_relation"):
            relation_parts.append(f"input={row.get('preserved_input_digest_relation')}")
        if row.get("rowid_relation"):
            relation_parts.append(f"rowid={row.get('rowid_relation')}")
        if input_capture_state != "missing-both" and row.get("preserved_input_columns_relation"):
            relation_parts.append(f"input-columns={row.get('preserved_input_columns_relation')}")
        if input_capture_state != "missing-both" and (default_brief.get("preserved_input_kinds") or reset_brief.get("preserved_input_kinds")) and row.get("preserved_input_summary_relation"):
            relation_parts.append(f"input-summary={row.get('preserved_input_summary_relation')}")
        relation_label = f" [{'; '.join(relation_parts)}]" if relation_parts else ""
        entries.append(
            f"{row.get('hash_prefix', '<none>')}{relation_label}: default={render_llm_cache_row_brief(default_brief)} -> reset={render_llm_cache_row_brief(reset_brief)}"
        )
    return " || ".join(entries) or "<none>"


def first_family_residual_position(
    family_summary: dict[str, Any],
    *,
    first_key: str,
    second_key: str,
    third_key: str,
    fourth_key: str,
    full_key: str,
) -> int | str | None:
    if not family_summary.get(first_key):
        return 1
    if not family_summary.get(second_key):
        return 2
    if not family_summary.get(third_key):
        return 3
    if not family_summary.get(fourth_key):
        return 4
    if not family_summary.get(full_key):
        return ">4"
    return None


def render_family_residual_position(position: int | str | None) -> str:
    if position is None:
        return "<none>"
    if position == ">4":
        return "later than query #4"
    return f"query #{position}"


def residual_position_rank(position: int | str | None) -> int | None:
    if position is None:
        return None
    if position == ">4":
        return 5
    return int(position)


def request_family_residual_position(family_summary: dict[str, Any], *, reset: bool = False) -> int | str | None:
    return first_family_residual_position(
        family_summary,
        first_key=(
            "split_reset_revealed_first_typed_query_matches_any_maintained_run"
            if reset
            else "split_revealed_first_typed_query_matches_any_maintained_run"
        ),
        second_key=(
            "split_reset_revealed_second_typed_query_matches_any_maintained_run"
            if reset
            else "split_revealed_second_typed_query_matches_any_maintained_run"
        ),
        third_key=(
            "split_reset_revealed_third_typed_query_matches_any_maintained_run"
            if reset
            else "split_revealed_third_typed_query_matches_any_maintained_run"
        ),
        fourth_key=(
            "split_reset_revealed_fourth_typed_query_matches_any_maintained_run"
            if reset
            else "split_revealed_fourth_typed_query_matches_any_maintained_run"
        ),
        full_key=(
            "split_reset_revealed_typed_query_matches_any_maintained_run"
            if reset
            else "split_revealed_typed_query_matches_any_maintained_run"
        ),
    )



def typed_plan_family_residual_position(family_summary: dict[str, Any], *, reset: bool = False) -> int | str | None:
    return first_family_residual_position(
        family_summary,
        first_key=(
            "split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run"
            if reset
            else "split_typed_plan_first_non_hyde_query_matches_any_maintained_run"
        ),
        second_key=(
            "split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run"
            if reset
            else "split_typed_plan_second_non_hyde_query_matches_any_maintained_run"
        ),
        third_key=(
            "split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run"
            if reset
            else "split_typed_plan_third_non_hyde_query_matches_any_maintained_run"
        ),
        fourth_key=(
            "split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run"
            if reset
            else "split_typed_plan_fourth_non_hyde_query_matches_any_maintained_run"
        ),
        full_key=(
            "split_reset_typed_plan_non_hyde_query_matches_any_maintained_run"
            if reset
            else "split_typed_plan_non_hyde_query_matches_any_maintained_run"
        ),
    )


def replay_query_family_residual_position(family_summary: dict[str, Any]) -> int | str | None:
    return first_family_residual_position(
        family_summary,
        first_key="split_query_document_first_query_matches_any_maintained_run",
        second_key="split_query_document_second_query_matches_any_maintained_run",
        third_key="split_query_document_third_query_matches_any_maintained_run",
        fourth_key="split_query_document_fourth_query_matches_any_maintained_run",
        full_key="split_query_document_signature_matches_any_maintained_run",
    )



def typed_plan_vs_request_residual_note(
    family_summary: dict[str, Any],
    *,
    reset: bool = False,
) -> str | None:
    typed_position = typed_plan_family_residual_position(family_summary, reset=reset)
    request_position = request_family_residual_position(family_summary, reset=reset)

    if typed_position is None and request_position is None:
        return None

    subject = "the split reset bundle" if reset else "the split bundle"
    typed_label = render_family_residual_position(typed_position)
    request_label = render_family_residual_position(request_position)
    typed_rank = residual_position_rank(typed_position)
    request_rank = residual_position_rank(request_position)

    if typed_rank is None:
        return (
            f"causal note: {subject} already overlaps a maintained family across the cached non-hyde typed-plan text, "
            f"but the revealed request-side typed query still reopens at {request_label}, so the surviving seam now points downstream of llm_cache typed-plan generation and toward request/bootstrap consumption."
        )
    if request_rank is None:
        return (
            f"causal note: {subject} already overlaps a maintained family across the revealed request-side typed-query text, "
            f"but the cached non-hyde typed-plan still reopens at {typed_label}, so llm_cache typed-plan generation remains the earlier lead and the request/bootstrap seam is not isolated yet."
        )
    if typed_rank < request_rank:
        return (
            f"causal note: {subject} first reopens in the cached non-hyde typed-plan at {typed_label}, "
            f"while the revealed request-side typed query does not reopen until {request_label}, so llm_cache typed-plan generation remains the earlier lead and request/bootstrap drift is not isolated yet."
        )
    if request_rank < typed_rank:
        return (
            f"causal note: {subject} first reopens in the revealed request-side typed query at {request_label}, "
            f"while the cached non-hyde typed-plan does not reopen until {typed_label}, so the surviving seam now points downstream of llm_cache typed-plan generation and toward request/bootstrap consumption."
        )
    return (
        f"causal note: {subject} first reopens at the same step in both the cached non-hyde typed-plan and the revealed request-side typed query ({typed_label}), "
        f"so this comparison still cannot separate llm_cache typed-plan drift from request/bootstrap drift at that step."
    )


def run_labels_with_same_typed_plan_hash_but_different_result(run_reports: list[dict[str, Any]]) -> list[str]:
    return [
        str(run.get("run_label") or "<none>")
        for run in run_reports
        if (run.get("typed_plan_comparison") or {}).get("same_hash_different_result_digest")
    ]


def run_labels_with_same_non_typed_llm_cache_rows_and_typed_plan_result_drift(
    run_reports: list[dict[str, Any]],
) -> list[str]:
    return [
        str(run.get("run_label") or "<none>")
        for run in run_reports
        if (run.get("typed_plan_comparison") or {}).get("same_hash_different_result_digest")
        and (run.get("non_typed_llm_cache_rows_comparison") or {}).get("relation") == "same"
    ]


def render_llm_cache_kind_counts(kind_counts: dict[str, Any] | None) -> str:
    if not isinstance(kind_counts, dict) or not kind_counts:
        return "<none>"
    parts: list[str] = []
    for kind in sorted(kind_counts):
        count = kind_counts.get(kind)
        parts.append(f"{kind}×{count}")
    return ", ".join(parts) or "<none>"


def render_non_typed_llm_cache_rows_line(
    summary: dict[str, Any] | None,
    *,
    label: str,
    left_label: str,
    right_label: str,
) -> str:
    summary = summary or {}
    kind_counts = summary.get("kind_counts") or {}
    return (
        f"{label}: {summary.get('relation', '<none>')}; "
        f"shared={summary.get('shared_count', 0)}; "
        f"{left_label}-only={summary.get('left_only_count', 0)}; "
        f"{right_label}-only={summary.get('right_only_count', 0)}; "
        f"kinds={summary.get('kind_counts_relation', '<none>')}"
        f" ({left_label}={render_llm_cache_kind_counts(kind_counts.get('left'))} | "
        f"{right_label}={render_llm_cache_kind_counts(kind_counts.get('right'))})"
    )


def render_human_report(report: dict[str, Any]) -> str:
    def format_text_best_match(best_match: dict[str, Any]) -> str:
        if not best_match:
            return "<none> (<none>)"
        similarity_ratio = best_match.get("similarity_ratio")
        similarity_label = (
            f"{similarity_ratio:.3f}"
            if isinstance(similarity_ratio, (int, float))
            else "<none>"
        )
        return (
            f"{best_match.get('run_label', '<none>')} "
            f"(ratio={similarity_label}; prefix={best_match.get('shared_prefix_length', '<none>')}; divergence={best_match.get('first_divergence', '<none>')})"
        )

    def format_sequence_value_evidence(*, split_value: Any, best_match: dict[str, Any]) -> str | None:
        split_preview = preview_sequence_value(split_value)
        maintained_preview = str(best_match.get("maintained_value_preview") or "<none>") if best_match else "<none>"
        run_label = str(best_match.get("run_label") or "<none>") if best_match else "<none>"
        if split_preview == "<none>" and maintained_preview == "<none>":
            return None
        return f"split={split_preview}; best-maintained[{run_label}]={maintained_preview}"

    def format_exact_family_value_evidence(
        *,
        split_value: Any,
        family_name: str,
        exact_family_id: str | None,
        exact_match_labels: list[str] | None,
    ) -> str | None:
        if not exact_family_id:
            return None
        family_entries = (maintained_family_summary.get(family_name) or {}).get("families") or []
        family_entry = next(
            (entry for entry in family_entries if entry.get("family_id") == exact_family_id),
            None,
        )
        if family_entry is None:
            return None
        if isinstance(split_value, list):
            split_preview = preview_sequence_value(split_value)
        else:
            split_preview = preview_text(split_value) if isinstance(split_value, str) else str(split_value or "<none>")
        maintained_preview = str(family_entry.get("value_preview") or "<none>")
        run_labels = ", ".join(exact_match_labels or []) or "<none>"
        if split_preview == "<none>" and maintained_preview == "<none>":
            return None
        return (
            f"split={split_preview}; "
            f"maintained-family[{exact_family_id} | {run_labels}]={maintained_preview}"
        )

    def query_best_match_for_position(
        *,
        best_matches: dict[str, Any],
        position: int,
        request_side: bool | None = None,
        replay_query: bool = False,
        reset: bool = False,
    ) -> dict[str, Any]:
        if replay_query:
            query_document_keys = {
                1: "query_document_first_query",
                2: "query_document_second_query",
                3: "query_document_third_query",
                4: "query_document_fourth_query",
            }
            key = query_document_keys.get(position)
            return best_matches.get(key) or {}
        request_keys = {
            1: "revealed_first_typed_query",
            2: "revealed_second_typed_query",
            3: "revealed_third_typed_query",
            4: "revealed_fourth_typed_query",
        }
        typed_keys = {
            1: "typed_plan_first_non_hyde_query",
            2: "typed_plan_second_non_hyde_query",
            3: "typed_plan_third_non_hyde_query",
            4: "typed_plan_fourth_non_hyde_query",
        }
        key = (request_keys if request_side else typed_keys).get(position)
        if key is None:
            return {}
        if reset:
            key = f"reset_{key}"
        return best_matches.get(key) or {}

    def split_query_value_for_position(
        *,
        split_run: dict[str, Any],
        position: int,
        request_side: bool | None = None,
        replay_query: bool = False,
    ) -> list[str]:
        value = (
            query_document_nth_query_from_run(split_run, position)
            if replay_query
            else (
                revealed_nth_typed_query_from_run(split_run, position)
                if request_side
                else typed_plan_nth_non_hyde_query_from_run(split_run, position)
            )
        )
        return [value] if value is not None else []

    def residual_query_evidence_entry(
        *,
        family_summary: dict[str, Any],
        best_matches: dict[str, Any],
        split_run: dict[str, Any],
        request_side: bool | None = None,
        replay_query: bool = False,
        reset: bool = False,
    ) -> tuple[int, str] | None:
        position = (
            replay_query_family_residual_position(family_summary)
            if replay_query
            else (
                request_family_residual_position(family_summary, reset=reset)
                if request_side
                else typed_plan_family_residual_position(family_summary, reset=reset)
            )
        )
        if not isinstance(position, int) or position < 1 or position > 4:
            return None
        evidence = format_sequence_value_evidence(
            split_value=split_query_value_for_position(
                split_run=split_run,
                position=position,
                request_side=request_side,
                replay_query=replay_query,
            ),
            best_match=query_best_match_for_position(
                best_matches=best_matches,
                position=position,
                request_side=request_side,
                replay_query=replay_query,
                reset=reset,
            ),
        )
        if evidence is None:
            return None
        return position, evidence

    def append_residual_query_evidence(
        lines: list[str],
        *,
        family_summary: dict[str, Any],
        best_matches: dict[str, Any],
        split_run: dict[str, Any],
        request_side: bool | None = None,
        replay_query: bool = False,
        reset: bool = False,
    ) -> None:
        entry = residual_query_evidence_entry(
            family_summary=family_summary,
            best_matches=best_matches,
            split_run=split_run,
            request_side=request_side,
            replay_query=replay_query,
            reset=reset,
        )
        if entry is None:
            return
        position, evidence = entry
        prefix = "cache-reset " if reset else ""
        subject = "replay-query" if replay_query else ("request" if request_side else "typed-plan")
        lines.append(f"{prefix}raw {subject} query-#{position} evidence: {evidence}")

    split = report["split"]
    cache_reset = report.get("cache_reset") or {}
    split_cache_reset = cache_reset.get("split") or {}
    split_reset_order = split_cache_reset.get("reset_order") or []
    lines = [
        f"split bundle: {report['split_bundle_dir']}",
        f"maintained report: {report['maintained_report_dir']}",
        f"split order: {', '.join(split['order']) or '<none>'}",
        f"split smart-query order: {', '.join(split.get('smart_query_order') or []) or '<none>'}",
        f"split qmd vs smart-query divergence: {split.get('order_vs_smart_query_first_divergence', '<none>')}",
        f"split replay order: {', '.join(split['replay_order']) or '<none>'}",
        f"split smart-query replay order: {', '.join(split.get('smart_query_replay_order') or []) or '<none>'}",
        f"split qmd vs qmd-replay divergence: {split['order_vs_replay_first_divergence']}",
        f"split qmd-replay vs smart-query-replay divergence: {split.get('replay_vs_smart_query_replay_first_divergence', '<none>')}",
        f"split qmd-replay vs smart-query-replay shared prefix length: {split.get('replay_vs_smart_query_replay_shared_prefix_length', 0)}",
        f"split qmd-after-reset order: {', '.join(split_reset_order) or '<none>'}",
        f"split qmd vs qmd-after-reset divergence: {split_cache_reset.get('order_first_divergence', '<none>')}",
        f"split query count: {split['query_count'] or '<none>'}",
        f"split expansion signature: {' | '.join(split['expansion_signature']) or '<none>'}",
        f"split replay query source: {split.get('query_document_source') or '<none>'}",
        f"split replay query: {' | '.join(split.get('query_document_signature') or []) or '<none>'}",
        f"split revealed typed query: {' | '.join(split.get('revealed_typed_query') or []) or '<none>'}",
        f"split revealed hyde text: {preview_text(split.get('revealed_hyde_text')) or '<none>'}",
        f"split store_config hash match: {split['store_config_hash_match'] or '<none>'}",
        f"split canonical pre/post workspace digests: {split['canonical_pre_workspace_digest']} / {split['canonical_post_workspace_digest']}",
        f"split canonical pre/post workspace-manifest-structure digests: {split.get('canonical_pre_workspace_manifest_structure_digest', '<none>')} / {split.get('canonical_post_workspace_manifest_structure_digest', '<none>')}",
        f"split canonical pre/post workspace-manifest-content digests: {split.get('canonical_pre_workspace_manifest_content_digest', '<none>')} / {split.get('canonical_post_workspace_manifest_content_digest', '<none>')}",
        f"split canonical pre/post path digests: {split['canonical_pre_paths_digest']} / {split['canonical_post_paths_digest']}",
        f"split canonical pre/post manifest-structure digests: {split['canonical_pre_manifest_structure_digest']} / {split['canonical_post_manifest_structure_digest']}",
        f"split canonical pre/post manifest-content digests: {split['canonical_pre_manifest_content_digest']} / {split['canonical_post_manifest_content_digest']}",
        f"split canonical pre/post models digests: {split['canonical_pre_models_digest']} / {split['canonical_post_models_digest']}",
        f"split canonical qmd command-context digest: {split['canonical_command_context_digest']}",
        f"split semantic qmd command-context digest: {split['semantic_command_context_digest']}",
        f"split canonical pre/post parsed config digests: {split['canonical_pre_parsed_config_digest']} / {split['canonical_post_parsed_config_digest']}",
        f"split canonical pre/post store_collections digests: {split['canonical_pre_store_collections_digest']} / {split['canonical_post_store_collections_digest']}",
    ]

    split_typed_rows = split.get("typed_plan_rows") or []
    if split_typed_rows:
        row = split_typed_rows[0]
        lines.append(
            f"split typed-plan row: hash={row.get('hash_prefix') or '<none>'} signature={' | '.join(row.get('query_signature') or []) or '<none>'}"
        )

    lines.append("")
    lines.append("maintained runs vs split:")
    for run in report["maintained_runs"]:
        typed_hash = (run.get("typed_plan_hashes") or [None])[0]
        typed_hash_prefix = (typed_hash or "")[:12] or "<none>"
        typed_plan = run.get("typed_plan_comparison") or {}
        lines.append(
            f"- {run['run_label']}: order-divergence={run['order_first_divergence']}; query-count={run['query_count'] or '<none>'}; signature-divergence={run['expansion_signature_first_divergence']}; replay-query-source={run.get('query_document_source_relation', '<none>')}[{run.get('query_document_source') or '<none>'}]; replay-query-divergence={run.get('query_document_signature_first_divergence', '<none>')}; revealed-query-divergence={run.get('revealed_typed_query_first_divergence', '<none>')}; revealed-hyde={run.get('revealed_hyde_text_relation', '<none>')}; typed-plan-divergence={run['typed_plan_signature_first_divergence']}; typed-plan-hash={typed_hash_prefix}; same-hash-different-result={'yes' if typed_plan.get('same_hash_different_result_digest') else 'no'}; typed-plan-query={typed_plan.get('query_plan_first_divergence', '<none>')}; hyde={typed_plan.get('hyde_query_relation', '<none>')}; pre-workspace={run['canonical_pre_workspace_relation']}; post-workspace={run['canonical_post_workspace_relation']}; pre-workspace-manifest-structure={run.get('canonical_pre_workspace_manifest_structure_relation', '<none>')}; post-workspace-manifest-structure={run.get('canonical_post_workspace_manifest_structure_relation', '<none>')}; pre-workspace-manifest-content={run.get('canonical_pre_workspace_manifest_content_relation', '<none>')}; post-workspace-manifest-content={run.get('canonical_post_workspace_manifest_content_relation', '<none>')}; pre-paths={run['canonical_pre_paths_relation']}; post-paths={run['canonical_post_paths_relation']}; pre-manifest-structure={run['canonical_pre_manifest_structure_relation']}; post-manifest-structure={run['canonical_post_manifest_structure_relation']}; pre-manifest-content={run['canonical_pre_manifest_content_relation']}; post-manifest-content={run['canonical_post_manifest_content_relation']}; post-models={run['canonical_post_models_relation']}; command-context={run['canonical_command_context_relation']}; semantic-command-context={run['semantic_command_context_relation']}; post-store-config={run['store_config_hash_match'] or '<none>'}; pre-config={run['canonical_pre_parsed_config_relation']}; post-config={run['canonical_post_parsed_config_relation']}; post-store-collections={run['canonical_post_store_collections_relation']}"
        )

        pre_manifest_content_diff_paths = run.get("canonical_pre_manifest_content_diff_paths") or []
        post_manifest_content_diff_paths = run.get("canonical_post_manifest_content_diff_paths") or []
        if pre_manifest_content_diff_paths or post_manifest_content_diff_paths:
            lines.append(
                f"  manifest-content diff paths: pre={', '.join(pre_manifest_content_diff_paths) or '<none>'} | post={', '.join(post_manifest_content_diff_paths) or '<none>'}"
            )

        pre_workspace_manifest_content_diff_paths = run.get("canonical_pre_workspace_manifest_content_diff_paths") or []
        post_workspace_manifest_content_diff_paths = run.get("canonical_post_workspace_manifest_content_diff_paths") or []
        if pre_workspace_manifest_content_diff_paths or post_workspace_manifest_content_diff_paths:
            lines.append(
                f"  workspace-manifest diff paths: pre={', '.join(pre_workspace_manifest_content_diff_paths) or '<none>'} | post={', '.join(post_workspace_manifest_content_diff_paths) or '<none>'}"
            )

        pre_models_diff_paths = run.get("canonical_pre_models_diff_paths") or []
        post_models_diff_paths = run.get("canonical_post_models_diff_paths") or []
        if pre_models_diff_paths or post_models_diff_paths:
            lines.append(
                f"  models diff paths: pre={', '.join(pre_models_diff_paths) or '<none>'} | post={', '.join(post_models_diff_paths) or '<none>'}"
            )

        pre_vector_tables = run.get("pre_vector_index_table_relations") or {}
        post_vector_tables = run.get("post_vector_index_table_relations") or {}
        pre_raw_only_tables = [
            table_name
            for table_name, summary in pre_vector_tables.items()
            if summary.get("canonicalizes_raw_diff")
        ]
        post_raw_only_tables = [
            table_name
            for table_name, summary in post_vector_tables.items()
            if summary.get("canonicalizes_raw_diff")
        ]
        if (
            run.get("raw_pre_vector_index_relation") == "different"
            or run.get("raw_post_vector_index_relation") == "different"
            or pre_raw_only_tables
            or post_raw_only_tables
        ):
            lines.append(
                f"  vector-index raw/canonical: pre={run.get('raw_pre_vector_index_relation', '<none>')}->{run.get('canonical_pre_vector_index_relation', '<none>')}->{run.get('canonical_pre_vector_index_shape_relation', '<none>')} | post={run.get('raw_post_vector_index_relation', '<none>')}->{run.get('canonical_post_vector_index_relation', '<none>')}->{run.get('canonical_post_vector_index_shape_relation', '<none>')}"
            )
        if pre_raw_only_tables or post_raw_only_tables:
            lines.append(
                f"  vector-index tables that differ only in raw wrapper noise: pre={', '.join(pre_raw_only_tables) or '<none>'} | post={', '.join(post_raw_only_tables) or '<none>'}"
            )

        pre_vector_semantics_relation = run.get("canonical_pre_vector_index_semantics_relation")
        post_vector_semantics_relation = run.get("canonical_post_vector_index_semantics_relation")
        if pre_vector_semantics_relation == "same" or post_vector_semantics_relation == "same":
            lines.append(
                f"  vector-index semantics: pre={pre_vector_semantics_relation or '<none>'} | post={post_vector_semantics_relation or '<none>'}"
            )
        if (
            post_vector_semantics_relation == "same"
            and run.get("canonical_post_vector_index_relation") == "different"
        ):
            lines.append(
                "  vector-index active rowid→vector signatures still match post-query, so the remaining vec-index blob diffs look like storage-layout noise rather than a semantic producer-input split."
            )
        elif post_vector_semantics_relation == "different":
            lines.append(
                f"  vector-index semantic diff paths: pre={', '.join(run.get('canonical_pre_vector_index_semantics_diff_paths') or []) or '<none>'} | post={', '.join(run.get('canonical_post_vector_index_semantics_diff_paths') or []) or '<none>'}"
            )

        post_content_vectors = run.get("post_content_vectors_table_relation") or {}
        if post_content_vectors.get("canonicalizes_raw_diff"):
            lines.append(
                "  content_vectors raw diff canonicalizes away, so persisted embedding rows still match semantically post-query."
            )

        hyde_previews = typed_plan.get("hyde_query_previews") or {}
        if hyde_previews.get("left") or hyde_previews.get("right"):
            lines.append(
                f"  hyde previews: maintained={hyde_previews.get('left') or '<none>'} | split={hyde_previews.get('right') or '<none>'}"
            )
        if typed_plan.get("hash_relation") == "same":
            input_capture_state = render_preserved_input_capture_state(
                typed_plan.get("preserved_input_capture"),
                left_key="left",
                right_key="right",
                left_label="maintained",
                right_label="split",
            )
            input_parts = [f"typed-plan preserved input: capture={input_capture_state}"]
            if input_capture_state != "missing-both":
                input_parts.append(f"columns={typed_plan.get('preserved_input_columns_relation', '<none>')}")
                input_briefs = typed_plan.get("preserved_input_briefs") or {}
                left_brief = input_briefs.get("left") or {}
                right_brief = input_briefs.get("right") or {}
                if left_brief or right_brief:
                    input_parts.append(f"summary={typed_plan.get('preserved_input_summary_relation', '<none>')}")
                if left_brief or right_brief:
                    input_parts.append(
                        "briefs="
                        + f"maintained={left_brief or '<none>'} | split={right_brief or '<none>'}"
                    )
            lines.append("  " + "; ".join(input_parts))
        typed_rowids = typed_plan.get("rowids") or {}
        if "left" in typed_rowids or "right" in typed_rowids:
            lines.append(
                "  "
                + render_llm_cache_rowid_line(
                    typed_plan,
                    label="typed-plan llm-cache rowid",
                    relation_key="rowid_relation",
                    rowids_key="rowids",
                    left_key="left",
                    right_key="right",
                    left_label="maintained",
                    right_label="split",
                )
            )
        lines.append(
            "  "
            + render_llm_cache_preserved_input_inventory_line(
                run.get("llm_cache_preserved_input_comparison"),
                label="llm-cache preserved input inventory",
                left_key="left",
                right_key="right",
                left_label="maintained",
                right_label="split",
            )
        )
        lines.append(
            "  "
            + render_non_typed_llm_cache_rows_line(
                run.get("non_typed_llm_cache_rows_comparison"),
                label="non-typed llm-cache rows",
                left_label="maintained",
                right_label="split",
            )
        )
        snapshot_column_inventory = run.get("llm_cache_column_inventory_comparison") or {}
        snapshot_row_columns = (snapshot_column_inventory.get("llm_cache_row_columns") or {})
        if snapshot_row_columns.get("left") or snapshot_row_columns.get("right"):
            lines.append(
                "  "
                + render_llm_cache_column_inventory_line(
                    snapshot_column_inventory,
                    label="llm-cache row columns inventory",
                    relation_key="llm_cache_row_columns_relation",
                    columns_key="llm_cache_row_columns",
                    left_key="left",
                    right_key="right",
                    left_label="maintained",
                    right_label="split",
                )
            )
        snapshot_extra_columns = (snapshot_column_inventory.get("llm_cache_extra_columns") or {})
        if "left" in snapshot_extra_columns or "right" in snapshot_extra_columns:
            lines.append(
                "  "
                + render_llm_cache_column_inventory_line(
                    snapshot_column_inventory,
                    label="llm-cache extra columns inventory",
                    relation_key="llm_cache_extra_columns_relation",
                    columns_key="llm_cache_extra_columns",
                    left_key="left",
                    right_key="right",
                    left_label="maintained",
                    right_label="split",
                )
            )
        typed_row_columns = (typed_plan.get("llm_cache_row_columns") or {})
        if typed_row_columns.get("left") or typed_row_columns.get("right"):
            lines.append(
                "  "
                + render_llm_cache_column_inventory_line(
                    typed_plan,
                    label="typed-plan llm-cache row columns",
                    relation_key="llm_cache_row_columns_relation",
                    columns_key="llm_cache_row_columns",
                    left_key="left",
                    right_key="right",
                    left_label="maintained",
                    right_label="split",
                )
            )
        typed_extra_columns = (typed_plan.get("llm_cache_extra_columns") or {})
        if "left" in typed_extra_columns or "right" in typed_extra_columns:
            lines.append(
                "  "
                + render_llm_cache_column_inventory_line(
                    typed_plan,
                    label="typed-plan llm-cache extra columns",
                    relation_key="llm_cache_extra_columns_relation",
                    columns_key="llm_cache_extra_columns",
                    left_key="left",
                    right_key="right",
                    left_label="maintained",
                    right_label="split",
                )
            )

        command_context_diff_paths = run.get("canonical_command_context_diff_paths") or []
        if command_context_diff_paths:
            lines.append(
                f"  command-context diff paths: {', '.join(command_context_diff_paths)}"
            )
        if run.get("semantic_command_context_normalizes_canonical_diff"):
            lines.append(f"  {semantic_command_context_note(command_context_diff_paths)}")

    cache_reset_family_summary = cache_reset.get("family_summary") or {}
    cache_reset_maintained_family_summary = cache_reset.get("maintained_family_summary") or {}
    lines.append("")
    lines.append("cache-reset transitions:")
    split_new_rows_label = "new-after-post-reset-snapshot"
    if split_cache_reset.get("post_reset_snapshot_includes_qmd_replay_rows"):
        split_new_rows_label += "(includes-qmd-replay-rows)"
    split_hash_reuse = split_cache_reset.get("llm_cache_hash_reuse") or {}
    lines.append(
        f"- split: order-divergence={split_cache_reset.get('order_first_divergence', '<none>')}; revealed-query-divergence={split_cache_reset.get('revealed_typed_query_first_divergence', '<none>')}; revealed-hyde={preview_text(split_cache_reset.get('reset_revealed_hyde_text')) or '<none>'}; typed-plan-divergence={split_cache_reset.get('typed_plan_signature_first_divergence', '<none>')}; typed-plan-source={split_cache_reset.get('typed_plan_source', '<none>')}; same-hash-different-result={'yes' if (split_cache_reset.get('typed_plan_comparison') or {}).get('same_hash_different_result_digest') else 'no'}; llm-cache-rows={split_cache_reset.get('llm_cache_row_counts', {}).get('after_default_query', 0)}->{split_cache_reset.get('llm_cache_row_counts', {}).get('after_reset_before_query', 0)}->{split_cache_reset.get('llm_cache_row_counts', {}).get('after_reset_query', 0)}; removed={split_cache_reset.get('llm_cache_result_delta', {}).get('removed_after_reset', 0)}; {split_new_rows_label}={split_cache_reset.get('llm_cache_result_delta', {}).get('new_after_reset_post_snapshot', 0)}; shared-hashes={split_hash_reuse.get('shared_hash_count', 0)}; shared-hash-different-result={split_hash_reuse.get('same_hash_different_result_count', 0)}; manifest-structure={split_cache_reset.get('canonical_manifest_structure_relation', '<none>')}; workspace-manifest-structure={split_cache_reset.get('canonical_workspace_manifest_structure_relation', '<none>')}; workspace-manifest-content={split_cache_reset.get('canonical_workspace_manifest_content_relation', '<none>')}; post-models={split_cache_reset.get('canonical_models_relation', '<none>')}; command-context-digest={split_cache_reset.get('canonical_command_context_digest', '<none>')}; semantic-command-context-digest={split_cache_reset.get('semantic_command_context_digest', '<none>')}; post-config={split_cache_reset.get('canonical_parsed_config_relation', '<none>')}; post-store-config={split_cache_reset.get('canonical_store_config_relation', '<none>')}; store-config-hash={split_cache_reset.get('store_config_hash_match') or '<none>'}"
    )
    split_cache_reset_typed = split_cache_reset.get("typed_plan_comparison") or {}
    split_cache_reset_hyde = split_cache_reset_typed.get("hyde_query_previews") or {}
    if split_cache_reset_hyde.get("left") or split_cache_reset_hyde.get("right"):
        lines.append(
            f"  split hyde previews: default={split_cache_reset_hyde.get('left') or '<none>'} | reset={split_cache_reset_hyde.get('right') or '<none>'}"
        )
    if split_cache_reset_typed.get("hash_relation") == "same":
        input_capture_state = render_preserved_input_capture_state(
            split_cache_reset_typed.get("preserved_input_capture"),
            left_key="left",
            right_key="right",
            left_label="default",
            right_label="reset",
        )
        input_parts = [f"split typed-plan preserved input: capture={input_capture_state}"]
        if input_capture_state != "missing-both":
            input_parts.append(f"columns={split_cache_reset_typed.get('preserved_input_columns_relation', '<none>')}")
            input_briefs = split_cache_reset_typed.get("preserved_input_briefs") or {}
            left_brief = input_briefs.get("left") or {}
            right_brief = input_briefs.get("right") or {}
            if left_brief or right_brief:
                input_parts.append(f"summary={split_cache_reset_typed.get('preserved_input_summary_relation', '<none>')}")
            if left_brief or right_brief:
                input_parts.append(
                    "briefs="
                    + f"default={left_brief or '<none>'} | reset={right_brief or '<none>'}"
                )
        lines.append("  " + "; ".join(input_parts))
    split_typed_rowids = split_cache_reset_typed.get("rowids") or {}
    if "left" in split_typed_rowids or "right" in split_typed_rowids:
        lines.append(
            "  "
            + render_llm_cache_rowid_line(
                split_cache_reset_typed,
                label="split typed-plan llm-cache rowid",
                relation_key="rowid_relation",
                rowids_key="rowids",
                left_key="left",
                right_key="right",
                left_label="default",
                right_label="reset",
            )
        )
    lines.append(
        "  "
        + render_llm_cache_preserved_input_inventory_line(
            split_cache_reset.get("llm_cache_preserved_input_comparison"),
            label="split llm-cache preserved input inventory",
            left_key="left",
            right_key="right",
            left_label="default",
            right_label="reset",
        )
    )
    split_snapshot_column_inventory = split_cache_reset.get("llm_cache_column_inventory_comparison") or {}
    split_snapshot_row_columns = (split_snapshot_column_inventory.get("llm_cache_row_columns") or {})
    if split_snapshot_row_columns.get("left") or split_snapshot_row_columns.get("right"):
        lines.append(
            "  "
            + render_llm_cache_column_inventory_line(
                split_snapshot_column_inventory,
                label="split llm-cache row columns inventory",
                relation_key="llm_cache_row_columns_relation",
                columns_key="llm_cache_row_columns",
                left_key="left",
                right_key="right",
                left_label="default",
                right_label="reset",
            )
        )
    split_snapshot_extra_columns = (split_snapshot_column_inventory.get("llm_cache_extra_columns") or {})
    if "left" in split_snapshot_extra_columns or "right" in split_snapshot_extra_columns:
        lines.append(
            "  "
            + render_llm_cache_column_inventory_line(
                split_snapshot_column_inventory,
                label="split llm-cache extra columns inventory",
                relation_key="llm_cache_extra_columns_relation",
                columns_key="llm_cache_extra_columns",
                left_key="left",
                right_key="right",
                left_label="default",
                right_label="reset",
            )
        )
    split_typed_row_columns = (split_cache_reset_typed.get("llm_cache_row_columns") or {})
    if split_typed_row_columns.get("left") or split_typed_row_columns.get("right"):
        lines.append(
            "  "
            + render_llm_cache_column_inventory_line(
                split_cache_reset_typed,
                label="split typed-plan llm-cache row columns",
                relation_key="llm_cache_row_columns_relation",
                columns_key="llm_cache_row_columns",
                left_key="left",
                right_key="right",
                left_label="default",
                right_label="reset",
            )
        )
    split_typed_extra_columns = (split_cache_reset_typed.get("llm_cache_extra_columns") or {})
    if "left" in split_typed_extra_columns or "right" in split_typed_extra_columns:
        lines.append(
            "  "
            + render_llm_cache_column_inventory_line(
                split_cache_reset_typed,
                label="split typed-plan llm-cache extra columns",
                relation_key="llm_cache_extra_columns_relation",
                columns_key="llm_cache_extra_columns",
                left_key="left",
                right_key="right",
                left_label="default",
                right_label="reset",
            )
        )
    if split_hash_reuse.get("same_hash_different_result_rows"):
        lines.append(
            f"  split same-hash/new-result rows: {render_llm_cache_hash_reuse_rows(split_hash_reuse)}"
        )
    split_manifest_content_diff_paths = split_cache_reset.get("canonical_manifest_content_diff_paths") or []
    if split_manifest_content_diff_paths:
        lines.append(
            f"  split manifest-content diff paths: {', '.join(split_manifest_content_diff_paths)}"
        )

    split_workspace_manifest_diff_paths = split_cache_reset.get("canonical_workspace_manifest_content_diff_paths") or []
    if split_workspace_manifest_diff_paths:
        lines.append(
            f"  split workspace-manifest diff paths: {', '.join(split_workspace_manifest_diff_paths)}"
        )

    split_models_diff_paths = split_cache_reset.get("canonical_models_diff_paths") or []
    if split_models_diff_paths:
        lines.append(
            f"  split models diff paths: {', '.join(split_models_diff_paths)}"
        )

    for run in cache_reset.get("maintained_runs") or []:
        typed_plan = run.get("typed_plan_comparison") or {}
        hash_reuse = run.get("llm_cache_hash_reuse") or {}
        lines.append(
            f"- {run.get('run_label', '<none>')}: order-divergence={run.get('order_first_divergence', '<none>')}; revealed-query-divergence={run.get('revealed_typed_query_first_divergence', '<none>')}; revealed-hyde={run.get('reset_revealed_hyde_text_relation', '<none>')}; typed-plan-divergence={run.get('typed_plan_signature_first_divergence', '<none>')}; typed-plan-source={run.get('typed_plan_source', '<none>')}; same-hash-different-result={'yes' if typed_plan.get('same_hash_different_result_digest') else 'no'}; llm-cache-rows={run.get('llm_cache_row_counts', {}).get('after_default_query', 0)}->{run.get('llm_cache_row_counts', {}).get('after_reset_before_query', 0)}->{run.get('llm_cache_row_counts', {}).get('after_reset_query', 0)}; removed={run.get('llm_cache_result_delta', {}).get('removed_after_reset', 0)}; regenerated={run.get('llm_cache_result_delta', {}).get('new_after_reset_post_snapshot', 0)}; shared-hashes={hash_reuse.get('shared_hash_count', 0)}; shared-hash-different-result={hash_reuse.get('same_hash_different_result_count', 0)}; manifest-structure={run.get('canonical_manifest_structure_relation', '<none>')}; workspace-manifest-structure={run.get('canonical_workspace_manifest_structure_relation', '<none>')}; workspace-manifest-content={run.get('canonical_workspace_manifest_content_relation', '<none>')}; post-models={run.get('canonical_models_relation', '<none>')}; command-context={run.get('canonical_command_context_relation', '<none>')}; semantic-command-context={run.get('semantic_command_context_relation', '<none>')}; post-config={run.get('canonical_parsed_config_relation', '<none>')}; post-store-config={run.get('canonical_store_config_relation', '<none>')}; store-config-hash={run.get('store_config_hash_match') or '<none>'}"
        )
        manifest_content_diff_paths = run.get("canonical_manifest_content_diff_paths") or []
        if manifest_content_diff_paths:
            lines.append(
                f"  manifest-content diff paths: {', '.join(manifest_content_diff_paths)}"
            )

        workspace_manifest_diff_paths = run.get("canonical_workspace_manifest_content_diff_paths") or []
        if workspace_manifest_diff_paths:
            lines.append(
                f"  workspace-manifest diff paths: {', '.join(workspace_manifest_diff_paths)}"
            )

        models_diff_paths = run.get("canonical_models_diff_paths") or []
        if models_diff_paths:
            lines.append(
                f"  models diff paths: {', '.join(models_diff_paths)}"
            )
        hyde_previews = typed_plan.get("hyde_query_previews") or {}
        if hyde_previews.get("left") or hyde_previews.get("right"):
            lines.append(
                f"  hyde previews: default={hyde_previews.get('left') or '<none>'} | reset={hyde_previews.get('right') or '<none>'}"
            )
        if typed_plan.get("hash_relation") == "same":
            input_capture_state = render_preserved_input_capture_state(
                typed_plan.get("preserved_input_capture"),
                left_key="left",
                right_key="right",
                left_label="default",
                right_label="reset",
            )
            input_parts = [f"typed-plan preserved input: capture={input_capture_state}"]
            if input_capture_state != "missing-both":
                input_parts.append(f"columns={typed_plan.get('preserved_input_columns_relation', '<none>')}")
                input_briefs = typed_plan.get("preserved_input_briefs") or {}
                left_brief = input_briefs.get("left") or {}
                right_brief = input_briefs.get("right") or {}
                if left_brief or right_brief:
                    input_parts.append(f"summary={typed_plan.get('preserved_input_summary_relation', '<none>')}")
                if left_brief or right_brief:
                    input_parts.append(
                        "briefs="
                        + f"default={left_brief or '<none>'} | reset={right_brief or '<none>'}"
                    )
            lines.append("  " + "; ".join(input_parts))
        typed_rowids = typed_plan.get("rowids") or {}
        if "left" in typed_rowids or "right" in typed_rowids:
            lines.append(
                "  "
                + render_llm_cache_rowid_line(
                    typed_plan,
                    label="typed-plan llm-cache rowid",
                    relation_key="rowid_relation",
                    rowids_key="rowids",
                    left_key="left",
                    right_key="right",
                    left_label="default",
                    right_label="reset",
                )
            )
        lines.append(
            "  "
            + render_llm_cache_preserved_input_inventory_line(
                run.get("llm_cache_preserved_input_comparison"),
                label="llm-cache preserved input inventory",
                left_key="left",
                right_key="right",
                left_label="default",
                right_label="reset",
            )
        )
        typed_row_columns = (typed_plan.get("llm_cache_row_columns") or {})
        if typed_row_columns.get("left") or typed_row_columns.get("right"):
            lines.append(
                "  "
                + render_llm_cache_column_inventory_line(
                    typed_plan,
                    label="typed-plan llm-cache row columns",
                    relation_key="llm_cache_row_columns_relation",
                    columns_key="llm_cache_row_columns",
                    left_key="left",
                    right_key="right",
                    left_label="default",
                    right_label="reset",
                )
            )
        typed_extra_columns = (typed_plan.get("llm_cache_extra_columns") or {})
        if "left" in typed_extra_columns or "right" in typed_extra_columns:
            lines.append(
                "  "
                + render_llm_cache_column_inventory_line(
                    typed_plan,
                    label="typed-plan llm-cache extra columns",
                    relation_key="llm_cache_extra_columns_relation",
                    columns_key="llm_cache_extra_columns",
                    left_key="left",
                    right_key="right",
                    left_label="default",
                    right_label="reset",
                )
            )
        if hash_reuse.get("same_hash_different_result_rows"):
            lines.append(
                f"  same-hash/new-result rows: {render_llm_cache_hash_reuse_rows(hash_reuse)}"
            )
        command_context_diff_paths = run.get("canonical_command_context_diff_paths") or []
        if command_context_diff_paths:
            lines.append(
                f"  command-context diff paths: {', '.join(command_context_diff_paths)}"
            )
        if run.get("semantic_command_context_normalizes_canonical_diff"):
            lines.append(f"  {semantic_command_context_note(command_context_diff_paths, reset=True)}")

    for family_name, label in (
        ("reset_order", "maintained cache-reset order families"),
        ("reset_typed_plan_signature", "maintained cache-reset typed-plan-signature families"),
        ("reset_typed_plan_non_hyde_query", "maintained cache-reset typed-plan non-hyde-query families"),
        ("reset_typed_plan_first_non_hyde_query", "maintained cache-reset typed-plan first non-hyde-query families"),
        ("reset_typed_plan_second_non_hyde_query", "maintained cache-reset typed-plan second non-hyde-query families"),
        ("reset_typed_plan_third_non_hyde_query", "maintained cache-reset typed-plan third non-hyde-query families"),
        ("reset_typed_plan_fourth_non_hyde_query", "maintained cache-reset typed-plan fourth non-hyde-query families"),
        ("reset_typed_plan_hyde_text", "maintained cache-reset typed-plan hyde-text families"),
        ("reset_revealed_typed_query", "maintained cache-reset revealed typed-query families"),
        ("reset_revealed_first_typed_query", "maintained cache-reset revealed first typed-query families"),
        ("reset_revealed_second_typed_query", "maintained cache-reset revealed second typed-query families"),
        ("reset_revealed_third_typed_query", "maintained cache-reset revealed third typed-query families"),
        ("reset_revealed_fourth_typed_query", "maintained cache-reset revealed fourth typed-query families"),
        ("reset_revealed_hyde_text", "maintained cache-reset revealed hyde-text families"),
    ):
        entries = (cache_reset_maintained_family_summary.get(family_name) or {}).get("families") or []
        if entries:
            lines.append(
                f"{label}: "
                + "; ".join(
                    f"{entry.get('family_id', '<none>')} [{', '.join(entry.get('run_labels') or []) or '<none>'}]: {entry.get('value_preview') or '<none>'}"
                    for entry in entries
                )
            )
    lines.append(
        f"cache-reset exact maintained order match present: {'yes' if cache_reset_family_summary.get('split_reset_order_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained typed-plan-signature match present: {'yes' if cache_reset_family_summary.get('split_reset_typed_plan_signature_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained typed-plan non-hyde-query match present: {'yes' if cache_reset_family_summary.get('split_reset_typed_plan_non_hyde_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained typed-plan first non-hyde-query match present: {'yes' if cache_reset_family_summary.get('split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained typed-plan second non-hyde-query match present: {'yes' if cache_reset_family_summary.get('split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained typed-plan third non-hyde-query match present: {'yes' if cache_reset_family_summary.get('split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained typed-plan fourth non-hyde-query match present: {'yes' if cache_reset_family_summary.get('split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained typed-plan hyde-text match present: {'yes' if cache_reset_family_summary.get('split_reset_typed_plan_hyde_text_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained revealed hyde-text match present: {'yes' if cache_reset_family_summary.get('split_reset_revealed_hyde_text_matches_any_maintained_run') else 'no'}"
    )
    cache_reset_same_hash_result_drift_labels = run_labels_with_same_typed_plan_hash_but_different_result(
        cache_reset.get("maintained_runs") or []
    )
    if cache_reset_same_hash_result_drift_labels:
        lines.append(
            "cache-reset family note: the split reset bundle already shares an llm_cache typed-plan hash with maintained reset runs "
            f"{', '.join(cache_reset_same_hash_result_drift_labels)}, but the cached typed-plan result digest still differs, so request/bootstrap hashing already overlaps and the surviving seam sits downstream of cache-key construction, inside typed-plan generation or result materialization."
        )
    if (
        cache_reset_family_summary.get("split_reset_order_matches_any_maintained_run")
        and not cache_reset_family_summary.get("split_reset_typed_plan_signature_matches_any_maintained_run")
    ):
        lines.append(
            "cache-reset family note: the split reset order now matches a maintained reset family, but the split reset typed-plan signature is still its own family."
        )
    elif not cache_reset_family_summary.get("split_reset_order_matches_any_maintained_run"):
        lines.append(
            "cache-reset family note: the split reset order is currently its own family, not an exact match for any maintained reset run."
        )
    if not cache_reset_family_summary.get("split_reset_typed_plan_signature_matches_any_maintained_run"):
        lines.append(
            "cache-reset family note: the split reset typed-plan signature is currently its own family, not an exact match for any maintained reset run."
        )
    if (
        cache_reset_family_summary.get("split_reset_order_matches_any_maintained_run")
        and not cache_reset_family_summary.get("split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run")
    ):
        lines.append(
            "cache-reset family note: even when the split reset order overlaps a maintained reset family, the split reset first non-hyde typed query is still its own family, so the surviving residual already starts at the very first typed query."
        )
    elif (
        cache_reset_family_summary.get("split_reset_typed_plan_first_non_hyde_query_matches_any_maintained_run")
        and not cache_reset_family_summary.get("split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run")
    ):
        lines.append(
            "cache-reset family note: the split reset first non-hyde typed query now matches a maintained reset family, but the second non-hyde typed query is still its own family, so the surviving residual is isolated to typed query #2."
        )
    elif (
        cache_reset_family_summary.get("split_reset_typed_plan_second_non_hyde_query_matches_any_maintained_run")
        and not cache_reset_family_summary.get("split_reset_typed_plan_third_non_hyde_query_matches_any_maintained_run")
    ):
        lines.append(
            "cache-reset family note: the split reset second non-hyde typed query now matches a maintained reset family, but the third non-hyde typed query is still its own family, so the surviving residual is isolated to typed query #3."
        )
    elif not cache_reset_family_summary.get("split_reset_typed_plan_non_hyde_query_matches_any_maintained_run"):
        if not cache_reset_family_summary.get("split_reset_typed_plan_fourth_non_hyde_query_matches_any_maintained_run"):
            lines.append(
                "cache-reset family note: the split reset third non-hyde typed query now matches a maintained reset family, but the fourth non-hyde typed query is still its own family, so the surviving residual is isolated to typed query #4."
            )
        else:
            lines.append(
                "cache-reset family note: the split reset fourth non-hyde typed query now matches a maintained reset family, so the remaining residual starts later than typed query #4 in the non-hyde typed-plan sequence."
            )
    if (
        cache_reset_family_summary.get("split_reset_order_matches_any_maintained_run")
        and not cache_reset_family_summary.get("split_reset_typed_plan_non_hyde_query_matches_any_maintained_run")
    ):
        lines.append(
            "cache-reset family note: even when the split reset order overlaps a maintained reset family, the split reset non-hyde typed-query text is still its own family, so the remaining residual starts before hyde prose."
        )
    elif (
        cache_reset_family_summary.get("split_reset_typed_plan_non_hyde_query_matches_any_maintained_run")
        and not cache_reset_family_summary.get("split_reset_typed_plan_hyde_text_matches_any_maintained_run")
    ):
        lines.append(
            "cache-reset family note: the split reset non-hyde typed-query text now matches a maintained reset family, so the remaining residual is isolated to hyde text."
        )
    if not cache_reset_family_summary.get("split_reset_typed_plan_hyde_text_matches_any_maintained_run"):
        lines.append(
            "cache-reset family note: the split reset typed-plan hyde text is currently its own family, not an exact match for any maintained reset run."
        )
    if not cache_reset_family_summary.get("split_reset_revealed_first_typed_query_matches_any_maintained_run"):
        lines.append(
            "cache-reset family note: the split reset revealed request-side first typed query is currently its own family, so the post-reset residual is already visible at typed query #1 before HYDE text and before the cached typed-plan result is consumed."
        )
    elif not cache_reset_family_summary.get("split_reset_revealed_typed_query_matches_any_maintained_run"):
        if not cache_reset_family_summary.get("split_reset_revealed_second_typed_query_matches_any_maintained_run"):
            lines.append(
                "cache-reset family note: the split reset revealed request-side first typed query now matches a maintained reset family, but the second typed query is still its own family, so the post-reset residual is isolated to typed query #2 before HYDE text and before the cached typed-plan result is consumed."
            )
        elif not cache_reset_family_summary.get("split_reset_revealed_third_typed_query_matches_any_maintained_run"):
            lines.append(
                "cache-reset family note: the split reset revealed request-side second typed query now matches a maintained reset family, but the third typed query is still its own family, so the post-reset residual is isolated to typed query #3 before HYDE text and before the cached typed-plan result is consumed."
            )
        elif not cache_reset_family_summary.get("split_reset_revealed_fourth_typed_query_matches_any_maintained_run"):
            lines.append(
                "cache-reset family note: the split reset revealed request-side third typed query now matches a maintained reset family, but the fourth typed query is still its own family, so the post-reset residual is isolated to typed query #4 before HYDE text and before the cached typed-plan result is consumed."
            )
        else:
            lines.append(
                "cache-reset family note: the split reset revealed request-side fourth typed query now matches a maintained reset family, so the remaining post-reset residual starts later than typed query #4 in the request-side typed-query sequence and still lands before HYDE text or typed-plan consumption."
            )
    elif not cache_reset_family_summary.get("split_reset_revealed_hyde_text_matches_any_maintained_run"):
        lines.append(
            "cache-reset family note: the split reset revealed request-side typed query now matches a maintained reset family, but the revealed HYDE text is still its own family, so the remaining post-reset residual is isolated to request-side HYDE prose."
        )
    cache_reset_causal_note = typed_plan_vs_request_residual_note(cache_reset_family_summary, reset=True)
    if cache_reset_causal_note:
        lines.append(cache_reset_causal_note)

    best = report["best_matches"]
    exact = report.get("exact_matches") or {}
    family = report.get("family_summary") or {}
    maintained_family_summary = report.get("maintained_family_summary") or {}
    order = best.get("order") or {}
    signature = best.get("expansion_signature") or {}
    typed_plan = best.get("typed_plan_signature") or {}
    query_document_signature = best.get("query_document_signature") or {}
    query_document_first_query = best.get("query_document_first_query") or {}
    query_document_second_query = best.get("query_document_second_query") or {}
    query_document_third_query = best.get("query_document_third_query") or {}
    query_document_fourth_query = best.get("query_document_fourth_query") or {}
    revealed_first_typed_query = best.get("revealed_first_typed_query") or {}
    revealed_second_typed_query = best.get("revealed_second_typed_query") or {}
    revealed_third_typed_query = best.get("revealed_third_typed_query") or {}
    revealed_fourth_typed_query = best.get("revealed_fourth_typed_query") or {}
    revealed_typed_query = best.get("revealed_typed_query") or {}
    non_hyde_typed_plan = best.get("typed_plan_non_hyde_query") or {}
    first_non_hyde_typed_plan = best.get("typed_plan_first_non_hyde_query") or {}
    second_non_hyde_typed_plan = best.get("typed_plan_second_non_hyde_query") or {}
    third_non_hyde_typed_plan = best.get("typed_plan_third_non_hyde_query") or {}
    fourth_non_hyde_typed_plan = best.get("typed_plan_fourth_non_hyde_query") or {}
    hyde_typed_plan = best.get("typed_plan_hyde_text") or {}
    reset_best = (report.get("cache_reset") or {}).get("best_matches") or {}
    branch_selector_summary = report.get("branch_selector_summary") or summarize_branch_selector_best_matches(report)
    reset_order_best = reset_best.get("reset_order") or {}
    reset_typed_plan_best = reset_best.get("reset_typed_plan_signature") or {}
    reset_typed_plan_non_hyde_best = reset_best.get("reset_typed_plan_non_hyde_query") or {}
    reset_typed_plan_first_non_hyde_best = reset_best.get("reset_typed_plan_first_non_hyde_query") or {}
    reset_typed_plan_second_non_hyde_best = reset_best.get("reset_typed_plan_second_non_hyde_query") or {}
    reset_typed_plan_third_non_hyde_best = reset_best.get("reset_typed_plan_third_non_hyde_query") or {}
    reset_typed_plan_fourth_non_hyde_best = reset_best.get("reset_typed_plan_fourth_non_hyde_query") or {}
    reset_typed_plan_hyde_best = reset_best.get("reset_typed_plan_hyde_text") or {}
    reset_revealed_first_typed_query_best = reset_best.get("reset_revealed_first_typed_query") or {}
    reset_revealed_second_typed_query_best = reset_best.get("reset_revealed_second_typed_query") or {}
    reset_revealed_third_typed_query_best = reset_best.get("reset_revealed_third_typed_query") or {}
    reset_revealed_fourth_typed_query_best = reset_best.get("reset_revealed_fourth_typed_query") or {}
    reset_revealed_typed_query_best = reset_best.get("reset_revealed_typed_query") or {}
    reset_revealed_hyde_best = reset_best.get("reset_revealed_hyde_text") or {}
    pre_vector_semantics = family.get("pre_vector_index_semantics") or {}
    post_vector_semantics = family.get("post_vector_index_semantics") or {}
    semantic_command_context = family.get("semantic_command_context") or {}
    semantic_command_context_focus_paths = family.get("semantic_command_context_focus_paths") or []
    maintained_default_control_focus_paths = family.get("maintained_default_control_focus_paths") or []
    pre_workspace_manifest_content = family.get("pre_workspace_manifest_content") or {}
    post_workspace_manifest_content = family.get("post_workspace_manifest_content") or {}
    pre_manifest_content = family.get("pre_manifest_content") or {}
    post_manifest_content = family.get("post_manifest_content") or {}
    pre_models = family.get("pre_models") or {}
    post_models = family.get("post_models") or {}
    lines.append("")
    for family_name, label in (
        ("order", "maintained final-order families"),
        ("expansion_signature", "maintained expansion-signature families"),
        ("typed_plan_signature", "maintained typed-plan-signature families"),
        ("query_document_source", "maintained replay-query-source families"),
        ("query_document_signature", "maintained replay-query families"),
        ("query_document_first_query", "maintained replay-query first-query families"),
        ("query_document_second_query", "maintained replay-query second-query families"),
        ("query_document_third_query", "maintained replay-query third-query families"),
        ("query_document_fourth_query", "maintained replay-query fourth-query families"),
        ("typed_plan_non_hyde_query", "maintained typed-plan non-hyde-query families"),
        ("typed_plan_first_non_hyde_query", "maintained typed-plan first non-hyde-query families"),
        ("typed_plan_second_non_hyde_query", "maintained typed-plan second non-hyde-query families"),
        ("typed_plan_third_non_hyde_query", "maintained typed-plan third non-hyde-query families"),
        ("typed_plan_fourth_non_hyde_query", "maintained typed-plan fourth non-hyde-query families"),
        ("typed_plan_hyde_text", "maintained typed-plan hyde-text families"),
        ("revealed_typed_query", "maintained revealed typed-query families"),
        ("revealed_first_typed_query", "maintained revealed first typed-query families"),
        ("revealed_second_typed_query", "maintained revealed second typed-query families"),
        ("revealed_third_typed_query", "maintained revealed third typed-query families"),
        ("revealed_fourth_typed_query", "maintained revealed fourth typed-query families"),
        ("revealed_hyde_text", "maintained revealed hyde-text families"),
    ):
        entries = (maintained_family_summary.get(family_name) or {}).get("families") or []
        if entries:
            lines.append(
                f"{label}: "
                + "; ".join(
                    f"{entry.get('family_id', '<none>')} [{', '.join(entry.get('run_labels') or []) or '<none>'}]: {entry.get('value_preview') or '<none>'}"
                    for entry in entries
                )
            )
    if not family.get("split_query_document_source_matches_any_maintained_run"):
        lines.append(
            "family note: the split bundle replay query source is currently its own maintained family, so maintained-versus-split conclusions should treat replay provenance as an open seam rather than assuming both bundles are already being judged from the same qmd-state or request-side path."
        )
    else:
        replay_source_labels = ", ".join(family.get("split_query_document_source_exact_match_labels") or []) or "<none>"
        replay_source_family_id = family.get("split_query_document_source_exact_family_id") or "<none>"
        lines.append(
            f"family note: the split bundle replay query source already matches maintained replay-source family {replay_source_family_id} [{replay_source_labels}], so replay provenance is no longer the active maintained-versus-split seam on this comparison."
        )
    if family.get("split_query_document_source_matches_any_maintained_run") and not family.get("split_query_document_signature_matches_any_maintained_run"):
        if not family.get("split_query_document_first_query_matches_any_maintained_run"):
            lines.append(
                "family note: replay provenance now matches maintained, but the replay query document itself is still its own family starting at query #1, so the active residual has narrowed to request/bootstrap-produced replay query text rather than source selection."
            )
        elif not family.get("split_query_document_second_query_matches_any_maintained_run"):
            lines.append(
                "family note: replay provenance and replay query #1 now match maintained, but replay query #2 is still its own family, so the active residual has narrowed to the second request/bootstrap-produced replay query line."
            )
        elif not family.get("split_query_document_third_query_matches_any_maintained_run"):
            lines.append(
                "family note: replay provenance and replay queries #1-#2 now match maintained, but replay query #3 is still its own family, so the active residual has narrowed to the third request/bootstrap-produced replay query line."
            )
        elif not family.get("split_query_document_fourth_query_matches_any_maintained_run"):
            lines.append(
                "family note: replay provenance and replay queries #1-#3 now match maintained, but replay query #4 is still its own family, so the active residual has narrowed to the fourth request/bootstrap-produced replay query line."
            )
        else:
            lines.append(
                "family note: replay provenance already matches maintained, and replay query lines #1-#4 do too, so the remaining replay-query residual starts later than query #4 inside the request/bootstrap-produced replay document."
            )
    lines.append(
        f"best order match: {order.get('run_label', '<none>')} ({order.get('order_first_divergence', '<none>')})"
    )
    order_evidence = format_sequence_value_evidence(
        split_value=split.get("order") or [],
        best_match=order,
    )
    if order_evidence is not None:
        lines.append(f"order evidence: {order_evidence}")
    lines.append(
        f"best expansion-signature match: {signature.get('run_label', '<none>')} ({signature.get('expansion_signature_first_divergence', '<none>')})"
    )
    lines.append(
        f"best typed-plan-signature match: {typed_plan.get('run_label', '<none>')} ({typed_plan.get('typed_plan_signature_first_divergence', '<none>')})"
    )
    lines.append(
        f"best replay-query match: {query_document_signature.get('run_label', '<none>')} ({query_document_signature.get('first_divergence', '<none>')})"
    )
    replay_source_evidence = format_exact_family_value_evidence(
        split_value=split.get("query_document_source"),
        family_name="query_document_source",
        exact_family_id=family.get("split_query_document_source_exact_family_id"),
        exact_match_labels=family.get("split_query_document_source_exact_match_labels"),
    )
    if replay_source_evidence is not None:
        lines.append(f"replay source evidence: {replay_source_evidence}")
    lines.append(
        f"best replay-query first-query match: {query_document_first_query.get('run_label', '<none>')} ({query_document_first_query.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best replay-query second-query match: {query_document_second_query.get('run_label', '<none>')} ({query_document_second_query.get('first_divergence', '<none>')})"
    )
    append_residual_query_evidence(
        lines,
        family_summary=family,
        best_matches=best,
        split_run={"query_document_signature": split.get("query_document_signature") or []},
        replay_query=True,
    )
    lines.append(
        f"best replay-query third-query match: {query_document_third_query.get('run_label', '<none>')} ({query_document_third_query.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best replay-query fourth-query match: {query_document_fourth_query.get('run_label', '<none>')} ({query_document_fourth_query.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best cache-reset order match: {reset_order_best.get('run_label', '<none>')} ({reset_order_best.get('first_divergence', '<none>')})"
    )
    reset_order_evidence = format_sequence_value_evidence(
        split_value=split_cache_reset.get("reset_order") or [],
        best_match=reset_order_best,
    )
    if reset_order_evidence is not None:
        lines.append(f"cache-reset order evidence: {reset_order_evidence}")
    active_residual_query_evidence: list[str] = []
    for label, entry in (
        (
            "replay-query",
            residual_query_evidence_entry(
                family_summary=family,
                best_matches=best,
                split_run={"query_document_signature": split.get("query_document_signature") or []},
                replay_query=True,
            ),
        ),
        (
            "request",
            residual_query_evidence_entry(
                family_summary=family,
                best_matches=best,
                split_run={"revealed_typed_query": split.get("revealed_typed_query") or []},
                request_side=True,
            ),
        ),
        (
            "typed-plan",
            residual_query_evidence_entry(
                family_summary=family,
                best_matches=best,
                split_run={"typed_plan_rows": split.get("typed_plan_rows") or []},
                request_side=False,
            ),
        ),
        (
            "cache-reset request",
            residual_query_evidence_entry(
                family_summary=cache_reset_family_summary,
                best_matches=reset_best,
                split_run={"revealed_typed_query": split_cache_reset.get("reset_revealed_typed_query") or []},
                request_side=True,
                reset=True,
            ),
        ),
        (
            "cache-reset typed-plan",
            residual_query_evidence_entry(
                family_summary=cache_reset_family_summary,
                best_matches=reset_best,
                split_run=split_cache_reset,
                request_side=False,
                reset=True,
            ),
        ),
    ):
        if entry is not None:
            position, evidence = entry
            active_residual_query_evidence.append(f"{label} query-#{position}={evidence}")
    if active_residual_query_evidence:
        lines.append(
            "active residual query evidence: " + " | ".join(active_residual_query_evidence)
        )
    lines.append(
        f"best cache-reset typed-plan-signature match: {reset_typed_plan_best.get('run_label', '<none>')} ({reset_typed_plan_best.get('first_divergence', '<none>')})"
    )
    reset_typed_plan_evidence = format_sequence_value_evidence(
        split_value=typed_plan_signature_from_run(split_cache_reset),
        best_match=reset_typed_plan_best,
    )
    if reset_typed_plan_evidence is not None:
        lines.append(f"cache-reset typed-plan-signature evidence: {reset_typed_plan_evidence}")
    lines.append(
        f"best cache-reset revealed typed-query match: {reset_revealed_typed_query_best.get('run_label', '<none>')} ({reset_revealed_typed_query_best.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best cache-reset revealed first typed-query match: {reset_revealed_first_typed_query_best.get('run_label', '<none>')} ({reset_revealed_first_typed_query_best.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best cache-reset revealed second typed-query match: {reset_revealed_second_typed_query_best.get('run_label', '<none>')} ({reset_revealed_second_typed_query_best.get('first_divergence', '<none>')})"
    )
    append_residual_query_evidence(
        lines,
        family_summary=cache_reset_family_summary,
        best_matches=reset_best,
        split_run={"revealed_typed_query": split_cache_reset.get("reset_revealed_typed_query") or []},
        request_side=True,
        reset=True,
    )
    lines.append(
        f"best cache-reset revealed third typed-query match: {reset_revealed_third_typed_query_best.get('run_label', '<none>')} ({reset_revealed_third_typed_query_best.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best cache-reset revealed fourth typed-query match: {reset_revealed_fourth_typed_query_best.get('run_label', '<none>')} ({reset_revealed_fourth_typed_query_best.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best cache-reset revealed hyde-text match: {format_text_best_match(reset_revealed_hyde_best)}"
    )
    lines.append(
        f"best cache-reset typed-plan non-hyde-query match: {reset_typed_plan_non_hyde_best.get('run_label', '<none>')} ({reset_typed_plan_non_hyde_best.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best cache-reset typed-plan first non-hyde-query match: {reset_typed_plan_first_non_hyde_best.get('run_label', '<none>')} ({reset_typed_plan_first_non_hyde_best.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best cache-reset typed-plan second non-hyde-query match: {reset_typed_plan_second_non_hyde_best.get('run_label', '<none>')} ({reset_typed_plan_second_non_hyde_best.get('first_divergence', '<none>')})"
    )
    append_residual_query_evidence(
        lines,
        family_summary=cache_reset_family_summary,
        best_matches=reset_best,
        split_run=split_cache_reset,
        request_side=False,
        reset=True,
    )
    lines.append(
        f"best cache-reset typed-plan third non-hyde-query match: {reset_typed_plan_third_non_hyde_best.get('run_label', '<none>')} ({reset_typed_plan_third_non_hyde_best.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best cache-reset typed-plan fourth non-hyde-query match: {reset_typed_plan_fourth_non_hyde_best.get('run_label', '<none>')} ({reset_typed_plan_fourth_non_hyde_best.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best cache-reset typed-plan hyde-text match: {format_text_best_match(reset_typed_plan_hyde_best)}"
    )
    lines.append(
        f"best revealed typed-query match: {revealed_typed_query.get('run_label', '<none>')} ({revealed_typed_query.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best revealed first typed-query match: {revealed_first_typed_query.get('run_label', '<none>')} ({revealed_first_typed_query.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best revealed second typed-query match: {revealed_second_typed_query.get('run_label', '<none>')} ({revealed_second_typed_query.get('first_divergence', '<none>')})"
    )
    append_residual_query_evidence(
        lines,
        family_summary=family,
        best_matches=best,
        split_run={"revealed_typed_query": split.get("revealed_typed_query") or []},
        request_side=True,
    )
    lines.append(
        f"best revealed third typed-query match: {revealed_third_typed_query.get('run_label', '<none>')} ({revealed_third_typed_query.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best revealed fourth typed-query match: {revealed_fourth_typed_query.get('run_label', '<none>')} ({revealed_fourth_typed_query.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best revealed hyde-text match: {format_text_best_match(best.get('revealed_hyde_text') or {})}"
    )
    lines.append(
        f"best typed-plan non-hyde-query match: {non_hyde_typed_plan.get('run_label', '<none>')} ({non_hyde_typed_plan.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best typed-plan first non-hyde-query match: {first_non_hyde_typed_plan.get('run_label', '<none>')} ({first_non_hyde_typed_plan.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best typed-plan second non-hyde-query match: {second_non_hyde_typed_plan.get('run_label', '<none>')} ({second_non_hyde_typed_plan.get('first_divergence', '<none>')})"
    )
    append_residual_query_evidence(
        lines,
        family_summary=family,
        best_matches=best,
        split_run={"typed_plan_rows": split.get("typed_plan_rows") or []},
        request_side=False,
    )
    lines.append(
        f"best typed-plan third non-hyde-query match: {third_non_hyde_typed_plan.get('run_label', '<none>')} ({third_non_hyde_typed_plan.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best typed-plan fourth non-hyde-query match: {fourth_non_hyde_typed_plan.get('run_label', '<none>')} ({fourth_non_hyde_typed_plan.get('first_divergence', '<none>')})"
    )
    lines.append(
        f"best typed-plan hyde-text match: {format_text_best_match(hyde_typed_plan)}"
    )
    lines.append(
        f"best pre-query qmd-home manifest-content match: {format_relation_best_match(best.get('pre_manifest_content'))}"
    )
    lines.append(
        f"best post-query qmd-home manifest-content match: {format_relation_best_match(best.get('post_manifest_content'))}"
    )
    lines.append(
        f"best pre-query workspace-manifest-content match: {format_relation_best_match(best.get('pre_workspace_manifest_content'))}"
    )
    lines.append(
        f"best post-query workspace-manifest-content match: {format_relation_best_match(best.get('post_workspace_manifest_content'))}"
    )
    lines.append(
        f"best pre-query models-summary match: {format_relation_best_match(best.get('pre_models'))}"
    )
    lines.append(
        f"best post-query models-summary match: {format_relation_best_match(best.get('post_models'))}"
    )
    lines.append(
        f"best pre-query vector-index-semantics match: {format_relation_best_match(best.get('pre_vector_index_semantics'))}"
    )
    lines.append(
        f"best post-query vector-index-semantics match: {format_relation_best_match(best.get('post_vector_index_semantics'))}"
    )
    lines.append(
        f"best semantic qmd command-context match: {format_relation_best_match(best.get('semantic_command_context'))}"
    )
    lines.append(
        f"exact order match present: {'yes' if exact.get('order') else 'no'}"
    )
    lines.append(
        f"exact expansion-signature match present: {'yes' if exact.get('expansion_signature') else 'no'}"
    )
    lines.append(
        f"exact typed-plan-signature match present: {'yes' if exact.get('typed_plan_signature') else 'no'}"
    )
    lines.append(
        f"exact replay query source match present: {'yes' if exact.get('query_document_source') else 'no'}"
    )
    lines.append(
        f"exact replay-query match present: {'yes' if exact.get('query_document_signature') else 'no'}"
    )
    lines.append(
        f"exact replay-query first-query match present: {'yes' if family.get('split_query_document_first_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact replay-query second-query match present: {'yes' if family.get('split_query_document_second_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact replay-query third-query match present: {'yes' if family.get('split_query_document_third_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact replay-query fourth-query match present: {'yes' if family.get('split_query_document_fourth_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact revealed typed-query match present: {'yes' if exact.get('revealed_typed_query') else 'no'}"
    )
    lines.append(
        f"exact revealed first typed-query match present: {'yes' if family.get('split_revealed_first_typed_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact revealed second typed-query match present: {'yes' if family.get('split_revealed_second_typed_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact revealed third typed-query match present: {'yes' if family.get('split_revealed_third_typed_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact revealed fourth typed-query match present: {'yes' if family.get('split_revealed_fourth_typed_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact revealed hyde-text match present: {'yes' if exact.get('revealed_hyde_text') else 'no'}"
    )
    lines.append(
        f"exact typed-plan non-hyde-query match present: {'yes' if family.get('split_typed_plan_non_hyde_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact typed-plan first non-hyde-query match present: {'yes' if family.get('split_typed_plan_first_non_hyde_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact typed-plan second non-hyde-query match present: {'yes' if family.get('split_typed_plan_second_non_hyde_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact typed-plan third non-hyde-query match present: {'yes' if family.get('split_typed_plan_third_non_hyde_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact typed-plan fourth non-hyde-query match present: {'yes' if family.get('split_typed_plan_fourth_non_hyde_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact typed-plan hyde-text match present: {'yes' if family.get('split_typed_plan_hyde_text_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"exact pre-query manifest-content match present: {'yes' if exact.get('pre_manifest_content') else 'no'}"
    )
    lines.append(
        f"exact post-query manifest-content match present: {'yes' if exact.get('post_manifest_content') else 'no'}"
    )
    lines.append(
        f"exact pre-query workspace-manifest-content match present: {'yes' if exact.get('pre_workspace_manifest_content') else 'no'}"
    )
    lines.append(
        f"exact post-query workspace-manifest-content match present: {'yes' if exact.get('post_workspace_manifest_content') else 'no'}"
    )
    lines.append(
        f"exact pre-query models-summary match present: {'yes' if exact.get('pre_models') else 'no'}"
    )
    lines.append(
        f"exact post-query models-summary match present: {'yes' if exact.get('post_models') else 'no'}"
    )
    lines.append(
        f"exact pre-query vector-index-semantics match present: {'yes' if exact.get('pre_vector_index_semantics') else 'no'}"
    )
    lines.append(
        f"exact post-query vector-index-semantics match present: {'yes' if exact.get('post_vector_index_semantics') else 'no'}"
    )
    lines.append(
        f"exact semantic qmd command-context match present: {'yes' if exact.get('semantic_command_context') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained revealed typed-query match present: {'yes' if cache_reset_family_summary.get('split_reset_revealed_typed_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained revealed first typed-query match present: {'yes' if cache_reset_family_summary.get('split_reset_revealed_first_typed_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained revealed second typed-query match present: {'yes' if cache_reset_family_summary.get('split_reset_revealed_second_typed_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained revealed third typed-query match present: {'yes' if cache_reset_family_summary.get('split_reset_revealed_third_typed_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained revealed fourth typed-query match present: {'yes' if cache_reset_family_summary.get('split_reset_revealed_fourth_typed_query_matches_any_maintained_run') else 'no'}"
    )
    lines.append(
        f"cache-reset exact maintained revealed hyde-text match present: {'yes' if cache_reset_family_summary.get('split_reset_revealed_hyde_text_matches_any_maintained_run') else 'no'}"
    )

    if not family.get("split_order_matches_any_maintained_run"):
        lines.append(
            "family note: the split bundle final qmd order is currently its own family, not an exact match for any maintained run."
        )
    matched_non_closing_surfaces: list[str] = []
    residual_non_closing_surfaces: list[str] = []
    if family.get("split_order_matches_any_maintained_run"):
        order_match_label = str((best.get("order") or {}).get("run_label") or "<none>")
        matched_non_closing_surfaces.append(
            f"the split bundle final qmd order already matches maintained {order_match_label}"
        )
    if family.get("split_query_document_source_matches_any_maintained_run"):
        replay_source_family_id = str(family.get("split_query_document_source_exact_family_id") or "<none>")
        replay_source_labels = ", ".join(family.get("split_query_document_source_exact_match_labels") or []) or "<none>"
        matched_non_closing_surfaces.append(
            "replay provenance already matches maintained replay-source family "
            f"{replay_source_family_id} [{replay_source_labels}]"
        )
    if not family.get("split_expansion_signature_matches_any_maintained_run"):
        residual_non_closing_surfaces.append("the expansion signature is still its own family")
    if not family.get("split_query_document_signature_matches_any_maintained_run"):
        residual_non_closing_surfaces.append("replay-query text is still its own family")
    if matched_non_closing_surfaces and residual_non_closing_surfaces:
        lines.append(
            "family note: even though "
            + render_surface_list(matched_non_closing_surfaces)
            + ", "
            + render_surface_list(residual_non_closing_surfaces)
            + ", so exact order/provenance overlap is non-closing evidence on this comparison."
        )
    smart_query_replay_shared_prefix_length = int(split.get("replay_vs_smart_query_replay_shared_prefix_length") or 0)
    smart_query_replay_divergence = split.get("replay_vs_smart_query_replay_first_divergence")
    exact_local_replay_row = (
        split.get("replay_order")
        and split.get("order_vs_replay_first_divergence") == "none"
        and split.get("smart_query_replay_order")
        and smart_query_replay_divergence == "none"
    )
    if split.get("replay_order") and split.get("order_vs_replay_first_divergence") == "none" and not exact_local_replay_row:
        replay_overlap_non_closing_surfaces: list[str] = []
        if split.get("order_vs_smart_query_first_divergence") not in (None, "none"):
            replay_overlap_non_closing_surfaces.append("smart-query default still diverges")
        if not family.get("split_order_matches_any_maintained_run"):
            replay_overlap_non_closing_surfaces.append("maintained final order still diverges")
        if not family.get("split_query_document_second_query_matches_any_maintained_run"):
            replay_overlap_non_closing_surfaces.append("the maintained replay/query #2 seam is still open")
        elif not family.get("split_query_document_signature_matches_any_maintained_run"):
            replay_overlap_non_closing_surfaces.append("replay-query text is still its own family")
        if (
            split.get("order_vs_smart_query_first_divergence") == "none"
            and split_reset_order
            and first_divergence(split.get("order") or [], split_reset_order) in (None, "none")
            and split.get("smart_query_replay_order")
            and smart_query_replay_divergence not in (None, "none")
        ):
            lines.append(
                "family note: the split bundle qmd default, qmd replay, qmd-after-reset, and smart-query default already all exact-match on this checked row, but smart-query replay still diverges at "
                f"{smart_query_replay_divergence}"
                + (
                    "; " + render_surface_list(replay_overlap_non_closing_surfaces)
                    if replay_overlap_non_closing_surfaces
                    else ""
                )
                + ", so this row narrows the active local mismatch to smart-query replay rather than closing the checked family."
            )
        elif replay_overlap_non_closing_surfaces:
            lines.append(
                "family note: the split bundle final qmd order already exact-matches qmd replay, but "
                + render_surface_list(replay_overlap_non_closing_surfaces)
                + ", so exact qmd replay overlap is also non-closing evidence on this comparison."
            )
    if exact_local_replay_row:
        exact_local_replay_row_non_closing_surfaces: list[str] = []
        if split.get("order_vs_smart_query_first_divergence") not in (None, "none"):
            exact_local_replay_row_non_closing_surfaces.append("smart-query default still diverges")
        if split_reset_order and first_divergence(split.get("smart_query_replay_order") or [], split_reset_order) not in (
            None,
            "none",
        ):
            exact_local_replay_row_non_closing_surfaces.append("qmd-after-reset order still diverges")
        if not family.get("split_order_matches_any_maintained_run"):
            exact_local_replay_row_non_closing_surfaces.append("maintained final order still diverges")
        if not family.get("split_query_document_second_query_matches_any_maintained_run"):
            exact_local_replay_row_non_closing_surfaces.append("the maintained replay/query #2 seam is still open")
        elif not family.get("split_query_document_signature_matches_any_maintained_run"):
            exact_local_replay_row_non_closing_surfaces.append("replay-query text is still its own family")
        if exact_local_replay_row_non_closing_surfaces:
            lines.append(
                "family note: the split bundle final qmd order, qmd replay, and smart-query replay already all exact-match on this checked row, but "
                + render_surface_list(exact_local_replay_row_non_closing_surfaces)
                + ", so even the local qmd-default/qmd-replay/smart-query-replay overlap is non-closing evidence on this comparison."
            )
    elif (
        split.get("order_vs_smart_query_first_divergence") == "none"
        and split.get("replay_order")
        and split.get("smart_query_replay_order")
        and smart_query_replay_divergence == "none"
    ):
        exact_local_default_and_replay_lockstep_non_closing_surfaces: list[str] = []
        if split.get("order_vs_replay_first_divergence") not in (None, "none"):
            exact_local_default_and_replay_lockstep_non_closing_surfaces.append(
                "qmd default and qmd replay still split on this checked row at "
                + str(split.get("order_vs_replay_first_divergence"))
            )
        if split_reset_order and first_divergence(split.get("smart_query_replay_order") or [], split_reset_order) not in (
            None,
            "none",
        ):
            exact_local_default_and_replay_lockstep_non_closing_surfaces.append(
                "qmd-after-reset order still diverges"
            )
        if not family.get("split_order_matches_any_maintained_run"):
            exact_local_default_and_replay_lockstep_non_closing_surfaces.append(
                "maintained final order still diverges"
            )
        if not family.get("split_query_document_second_query_matches_any_maintained_run"):
            exact_local_default_and_replay_lockstep_non_closing_surfaces.append(
                "the maintained replay/query #2 seam is still open"
            )
        elif not family.get("split_query_document_signature_matches_any_maintained_run"):
            exact_local_default_and_replay_lockstep_non_closing_surfaces.append(
                "replay-query text is still its own family"
            )
        if exact_local_default_and_replay_lockstep_non_closing_surfaces:
            lines.append(
                "family note: the split bundle qmd default already exact-matches smart-query default and qmd replay already exact-matches smart-query replay on this checked row, but "
                + render_surface_list(exact_local_default_and_replay_lockstep_non_closing_surfaces)
                + ", so even that local smart-query/qmd default+replay alignment is non-closing evidence on this comparison."
            )
        if split_reset_order and first_divergence(split.get("smart_query_replay_order") or [], split_reset_order) not in (
            None,
            "none",
        ) and not family.get("split_query_document_second_query_matches_any_maintained_run"):
            lines.append(
                "family note: because the split bundle already aligns qmd default with smart-query default and qmd replay with smart-query replay on this checked row, the remaining active residual has narrowed past deterministic smart-query replay loss to qmd-after-reset order fanout plus the maintained replay/query #2 seam."
            )
        if (
            split_reset_order
            and first_divergence(split.get("order") or [], split_reset_order) in (None, "none")
            and not cache_reset_family_summary.get("split_reset_order_matches_any_maintained_run")
            and not family.get("split_query_document_second_query_matches_any_maintained_run")
        ):
            lines.append(
                "family note: the split bundle already aligns qmd default with smart-query default and qmd replay with smart-query replay on this checked row and qmd-after-reset already snaps back to that same split-default row, but maintained reset order is still its own family and the maintained replay/query #2 seam is still open, so the remaining active residual has narrowed further to maintained-branch selection rather than a local smart-query or local qmd reset mismatch."
            )
        if (
            split_reset_order
            and first_divergence(split.get("order") or [], split_reset_order) in (None, "none")
            and family.get("split_order_matches_any_maintained_run")
            and family.get("split_query_document_signature_matches_any_maintained_run")
            and not cache_reset_family_summary.get("split_reset_order_matches_any_maintained_run")
        ):
            lines.append(
                "family note: the split bundle already aligns qmd default with smart-query default and qmd replay with smart-query replay on this checked row, qmd-after-reset already snaps back to that same split-default row, and both maintained final order and replay-query text already share a maintained family, but maintained reset order is still its own family, so the remaining reset-side residual is maintained reset-family drift rather than a local qmd-after-reset mismatch."
            )
    elif (
        split.get("smart_query_replay_order")
        and split.get("replay_order")
        and smart_query_replay_divergence == "none"
    ):
        exact_smart_query_replay_non_closing_surfaces: list[str] = []
        if split.get("order_vs_smart_query_first_divergence") not in (None, "none"):
            exact_smart_query_replay_non_closing_surfaces.append("smart-query default still diverges")
        if split_reset_order and first_divergence(split.get("smart_query_replay_order") or [], split_reset_order) not in (
            None,
            "none",
        ):
            exact_smart_query_replay_non_closing_surfaces.append("qmd-after-reset order still diverges")
        if not family.get("split_order_matches_any_maintained_run"):
            exact_smart_query_replay_non_closing_surfaces.append("maintained final order still diverges")
        if not family.get("split_query_document_second_query_matches_any_maintained_run"):
            exact_smart_query_replay_non_closing_surfaces.append("the maintained replay/query #2 seam is still open")
        elif not family.get("split_query_document_signature_matches_any_maintained_run"):
            exact_smart_query_replay_non_closing_surfaces.append("replay-query text is still its own family")
        if exact_smart_query_replay_non_closing_surfaces:
            lines.append(
                "family note: the split bundle smart-query replay already exact-matches qmd replay, but "
                + render_surface_list(exact_smart_query_replay_non_closing_surfaces)
                + ", so even exact smart-query/qmd-replay overlap is also non-closing evidence on this comparison."
            )
    if (
        split.get("smart_query_replay_order")
        and split.get("replay_order")
        and smart_query_replay_shared_prefix_length > 0
        and smart_query_replay_divergence not in (None, "none")
    ):
        smart_query_replay_non_closing_surfaces: list[str] = []
        if split.get("order_vs_smart_query_first_divergence") not in (None, "none"):
            smart_query_replay_non_closing_surfaces.append("smart-query default still diverges")
        if not family.get("split_order_matches_any_maintained_run"):
            smart_query_replay_non_closing_surfaces.append("maintained final order still diverges")
        if not family.get("split_query_document_second_query_matches_any_maintained_run"):
            smart_query_replay_non_closing_surfaces.append("the maintained replay/query #2 seam is still open")
        elif not family.get("split_query_document_signature_matches_any_maintained_run"):
            smart_query_replay_non_closing_surfaces.append("replay-query text is still its own family")
        lines.append(
            "family note: the split bundle smart-query replay already shares the first "
            f"{smart_query_replay_shared_prefix_length} qmd replay rank"
            f"{'s' if smart_query_replay_shared_prefix_length != 1 else ''}, "
            f"but it still diverges at {smart_query_replay_divergence}"
            + (
                "; " + render_surface_list(smart_query_replay_non_closing_surfaces)
                if smart_query_replay_non_closing_surfaces
                else ""
            )
            + ", so replay-aware smart-query near-match is also non-closing evidence on this comparison."
        )
    if not family.get("split_expansion_signature_matches_any_maintained_run"):
        lines.append(
            "family note: the split bundle qmd expansion signature is currently its own family, not an exact match for any maintained run."
        )
    if not family.get("split_typed_plan_signature_matches_any_maintained_run"):
        lines.append(
            "family note: the split bundle cached typed-plan signature is currently its own family, not an exact match for any maintained run."
        )
    same_hash_result_drift_labels = run_labels_with_same_typed_plan_hash_but_different_result(report.get("maintained_runs") or [])
    if same_hash_result_drift_labels:
        lines.append(
            "family note: the split bundle already shares an llm_cache typed-plan hash with maintained runs "
            f"{', '.join(same_hash_result_drift_labels)}, but the cached typed-plan result digest still differs, so request/bootstrap hashing already overlaps and the surviving seam sits downstream of cache-key construction, inside typed-plan generation or result materialization."
        )
    same_non_typed_tail_labels = run_labels_with_same_non_typed_llm_cache_rows_and_typed_plan_result_drift(
        report.get("maintained_runs") or []
    )
    if same_non_typed_tail_labels:
        lines.append(
            "family note: maintained runs "
            f"{', '.join(same_non_typed_tail_labels)} already exact-match the split bundle across the non-typed llm_cache tail, "
            "so downstream score-row reuse is also non-closing evidence and the surviving seam remains inside typed-plan generation or result materialization."
        )
    if not family.get("split_revealed_first_typed_query_matches_any_maintained_run"):
        lines.append(
            "family note: the split bundle revealed request-side first typed query is currently its own family, so the maintained-versus-split residual is already visible at typed query #1 before HYDE text and before the cached typed-plan result is consumed."
        )
    elif not family.get("split_revealed_typed_query_matches_any_maintained_run"):
        if not family.get("split_revealed_second_typed_query_matches_any_maintained_run"):
            lines.append(
                "family note: the split bundle revealed request-side first typed query now matches a maintained family, but the second typed query is still its own family, so the maintained-versus-split residual is isolated to typed query #2 before HYDE text and before the cached typed-plan result is consumed."
            )
        elif not family.get("split_revealed_third_typed_query_matches_any_maintained_run"):
            lines.append(
                "family note: the split bundle revealed request-side second typed query now matches a maintained family, but the third typed query is still its own family, so the maintained-versus-split residual is isolated to typed query #3 before HYDE text and before the cached typed-plan result is consumed."
            )
        elif not family.get("split_revealed_fourth_typed_query_matches_any_maintained_run"):
            lines.append(
                "family note: the split bundle revealed request-side third typed query now matches a maintained family, but the fourth typed query is still its own family, so the maintained-versus-split residual is isolated to typed query #4 before HYDE text and before the cached typed-plan result is consumed."
            )
        else:
            lines.append(
                "family note: the split bundle revealed request-side fourth typed query now matches a maintained family, so the remaining maintained-versus-split residual starts later than typed query #4 in the request-side typed-query sequence and still lands before HYDE text or typed-plan consumption."
            )
    elif not family.get("split_revealed_hyde_text_matches_any_maintained_run"):
        lines.append(
            "family note: the split bundle revealed request-side typed query now matches a maintained family, but the revealed HYDE text is still its own family, so the remaining maintained-versus-split residual is isolated to request-side HYDE prose."
        )
    causal_note = typed_plan_vs_request_residual_note(family)
    if causal_note:
        lines.append(causal_note)
    if not family.get("split_typed_plan_first_non_hyde_query_matches_any_maintained_run"):
        lines.append(
            "family note: the split bundle first non-hyde typed query is currently its own family, so the maintained-versus-split residual already starts at the very first typed query."
        )
    elif not family.get("split_typed_plan_non_hyde_query_matches_any_maintained_run"):
        if not family.get("split_typed_plan_second_non_hyde_query_matches_any_maintained_run"):
            lines.append(
                "family note: the split bundle first non-hyde typed query now matches a maintained family, but the second non-hyde typed query is still its own family, so the surviving residual is isolated to typed query #2."
            )
        elif not family.get("split_typed_plan_third_non_hyde_query_matches_any_maintained_run"):
            lines.append(
                "family note: the split bundle second non-hyde typed query now matches a maintained family, but the third non-hyde typed query is still its own family, so the surviving residual is isolated to typed query #3."
            )
        elif not family.get("split_typed_plan_fourth_non_hyde_query_matches_any_maintained_run"):
            lines.append(
                "family note: the split bundle third non-hyde typed query now matches a maintained family, but the fourth non-hyde typed query is still its own family, so the surviving residual is isolated to typed query #4."
            )
        else:
            lines.append(
                "family note: the split bundle fourth non-hyde typed query now matches a maintained family, so the remaining residual starts later than typed query #4 in the non-hyde typed-plan sequence."
            )
    if not family.get("split_typed_plan_non_hyde_query_matches_any_maintained_run"):
        lines.append(
            "family note: the split bundle non-hyde typed-query text is currently its own family, so the maintained-versus-split residual starts before hyde prose."
        )
    elif not family.get("split_typed_plan_hyde_text_matches_any_maintained_run"):
        lines.append(
            "family note: the split bundle non-hyde typed-query text now matches a maintained family, so the remaining residual is isolated to hyde text."
        )
    if not family.get("split_typed_plan_hyde_text_matches_any_maintained_run"):
        lines.append(
            "family note: the split bundle typed-plan hyde text is currently its own family, not an exact match for any maintained run."
        )
    append_relation_family_summary(
        lines,
        pre_workspace_manifest_content,
        note_label="workspace-manifest family note",
        relation_description="pre-query workspace-manifest content",
        alignment_label="pre-query workspace-manifest family alignment",
        diff_path_label="pre-query workspace-manifest diff-path families",
    )
    append_relation_family_summary(
        lines,
        post_workspace_manifest_content,
        note_label="workspace-manifest family note",
        relation_description="post-query workspace-manifest content",
        alignment_label="post-query workspace-manifest family alignment",
        diff_path_label="post-query workspace-manifest diff-path families",
    )
    append_relation_family_summary(
        lines,
        pre_manifest_content,
        note_label="manifest-content family note",
        relation_description="pre-query qmd-home manifest-content",
        alignment_label="pre-query qmd-home manifest-content family alignment",
        diff_path_label="pre-query qmd-home manifest-content diff-path families",
    )
    append_relation_family_summary(
        lines,
        post_manifest_content,
        note_label="manifest-content family note",
        relation_description="post-query qmd-home manifest-content",
        alignment_label="post-query qmd-home manifest-content family alignment",
        diff_path_label="post-query qmd-home manifest-content diff-path families",
    )
    append_relation_family_summary(
        lines,
        pre_models,
        note_label="models family note",
        relation_description="pre-query models summary",
        alignment_label="pre-query models family alignment",
        diff_path_label="pre-query models diff-path families",
    )
    append_relation_family_summary(
        lines,
        post_models,
        note_label="models family note",
        relation_description="post-query models summary",
        alignment_label="post-query models family alignment",
        diff_path_label="post-query models diff-path families",
    )
    append_relation_family_summary(
        lines,
        pre_vector_semantics,
        note_label="vector-index family note",
        relation_description="pre-query vector-index semantics",
        alignment_label="pre-query vector-index semantic family alignment",
        diff_path_label="pre-query vector-index semantic diff-path families",
    )
    append_relation_family_summary(
        lines,
        post_vector_semantics,
        note_label="vector-index family note",
        relation_description="post-query vector-index semantics",
        alignment_label="post-query vector-index semantic family alignment",
        diff_path_label="post-query vector-index semantic diff-path families",
    )
    append_relation_family_summary(
        lines,
        semantic_command_context,
        note_label="semantic command-context family note",
        relation_description="semantic qmd command-context",
        alignment_label="semantic qmd command-context family alignment",
        diff_path_label="semantic qmd command-context diff-path families",
    )
    if semantic_command_context_focus_paths:
        lines.append(
            "semantic qmd command-context focus paths: "
            + render_semantic_command_context_focus_paths(semantic_command_context_focus_paths)
        )
    if maintained_default_control_focus_paths:
        lines.append(
            "maintained default-control semantic qmd command-context focus paths: "
            + render_maintained_default_control_focus_paths(maintained_default_control_focus_paths)
        )

    branch_entries = branch_selector_summary.get("entries") or []
    if branch_selector_summary.get("has_conflicting_families") and branch_entries:
        lines.append(
            "branch-selector note: the split bundle's best maintained matches still fan out across conflicting default/replay/reset families — "
            + "; ".join(
                f"{entry.get('surface', '<none>')}={entry.get('family_id') or '<none>'} [{', '.join(entry.get('family_run_labels') or []) or entry.get('run_label') or '<none>'}]"
                for entry in branch_entries
            )
            + " — so the active seam is still family selection across those paths rather than one coherent maintained branch."
        )

    if order and signature and order.get("run_label") != signature.get("run_label"):
        lines.append(
            "cross-family note: the split bundle aligns with one maintained family on final order and a different family on expansion signature."
        )
    if order and typed_plan and order.get("run_label") != typed_plan.get("run_label"):
        lines.append(
            "typed-plan note: the split bundle aligns with one maintained family on final order and a different family on cached typed-plan signature."
        )

    return "\n".join(lines)


def split_bundle_label_from_report(report: dict[str, Any]) -> str:
    value = str(report.get("split_bundle_dir") or "<none>")
    name = pathlib.Path(value).name
    return name or value


def split_bundle_chronology_sort_key(bundle_label: str, fallback_index: int) -> tuple[int, int, int, int, str]:
    normalized_label = pathlib.Path(str(bundle_label or "<none>")).name or str(bundle_label or "<none>")
    match = re.match(r"^(\d+)(?:-(\d+))?", normalized_label)
    if not match:
        return (0, 0, 0, fallback_index, normalized_label)
    primary = int(match.group(1))
    secondary = int(match.group(2) or 0)
    return (1, primary, secondary, fallback_index, normalized_label)


def summarize_latest_local_smart_query_red_anchor(
    reports: list[dict[str, Any]],
) -> dict[str, Any]:
    if len(reports) < 2:
        return {}

    evaluated_reports: list[dict[str, Any]] = []
    for fallback_index, report in enumerate(reports):
        bundle_label = split_bundle_label_from_report(report)
        split = report.get("split") or {}
        cache_reset_split = (report.get("cache_reset") or {}).get("split") or {}

        default_order = [str(item) for item in (split.get("order") or [])]
        smart_query_order = [str(item) for item in (split.get("smart_query_order") or [])]
        replay_order = [str(item) for item in (split.get("replay_order") or [])]
        smart_query_replay_order = [
            str(item) for item in (split.get("smart_query_replay_order") or [])
        ]
        reset_order = [str(item) for item in (cache_reset_split.get("reset_order") or [])]

        default_divergence = first_divergence(default_order, smart_query_order)
        replay_divergence = first_divergence(replay_order, smart_query_replay_order)
        reset_divergence = first_divergence(reset_order, smart_query_order) if reset_order else None

        reopened_local_review_lines: list[str] = []
        reopened_local_bucket_keys: list[str] = []
        if default_divergence != "none":
            reopened_local_bucket_keys.append("default_order")
            reopened_local_review_lines.append(
                f"default_order=default order ({default_divergence})"
            )
        if replay_divergence != "none":
            reopened_local_bucket_keys.append("replay_order")
            reopened_local_review_lines.append(
                f"replay_order=replay order ({replay_divergence})"
            )
        if reset_divergence not in (None, "none"):
            reopened_local_bucket_keys.append("after_reset_order")
            reopened_local_review_lines.append(
                f"after_reset_order=after-reset order ({reset_divergence})"
            )

        evaluated_reports.append(
            {
                "bundle_label": bundle_label,
                "split_bundle_dir": str(report.get("split_bundle_dir") or "<none>"),
                "sort_key": split_bundle_chronology_sort_key(bundle_label, fallback_index),
                "local_smart_query_green": (
                    default_divergence == "none" and replay_divergence == "none"
                ),
                "reopened_local_bucket_keys": reopened_local_bucket_keys,
                "reopened_local_review_lines": reopened_local_review_lines,
            }
        )

    locally_green_reports = [
        report for report in evaluated_reports if report.get("local_smart_query_green")
    ]
    locally_red_reports = [
        report for report in evaluated_reports if report.get("reopened_local_bucket_keys")
    ]
    if not locally_red_reports:
        return {}

    anchor = max(locally_red_reports, key=lambda report: report.get("sort_key"))
    earlier_locally_green_bundle_labels = [
        str(report.get("bundle_label") or "<none>")
        for report in locally_green_reports
        if report.get("sort_key") < anchor.get("sort_key")
    ]
    previous_locally_red_reports = [
        report
        for report in locally_red_reports
        if report.get("sort_key") < anchor.get("sort_key")
    ]
    previous_locally_red_anchor = (
        max(previous_locally_red_reports, key=lambda report: report.get("sort_key"))
        if previous_locally_red_reports
        else None
    )
    if not earlier_locally_green_bundle_labels and previous_locally_red_anchor is None:
        return {}

    reopened_local_bucket_keys = [
        str(bucket_key)
        for bucket_key in (anchor.get("reopened_local_bucket_keys") or [])
        if str(bucket_key).strip()
    ]
    reopened_local_bucket_labels = [
        compatibility_target_bucket_label(bucket_key)
        for bucket_key in reopened_local_bucket_keys
    ]
    reopened_local_review_lines = [
        str(line)
        for line in (anchor.get("reopened_local_review_lines") or [])
        if str(line).strip()
    ]
    reopened_local_bucket_phrase = ", ".join(reopened_local_bucket_labels) or "local smart-query seams"

    summary = f"newest locally red sibling {anchor.get('bundle_label', '<none>')} reopens {reopened_local_bucket_phrase}"
    if earlier_locally_green_bundle_labels:
        summary += " after earlier locally greener sibling"
        if len(earlier_locally_green_bundle_labels) != 1:
            summary += "s"
        summary += f" {', '.join(earlier_locally_green_bundle_labels)}"

    previous_locally_red_anchor_summary = None
    previous_locally_red_anchor_bundle_label = None
    previous_locally_red_anchor_bucket_keys: list[str] = []
    previous_locally_red_anchor_bucket_labels: list[str] = []
    previous_locally_red_anchor_review_lines: list[str] = []
    shared_reopened_local_bucket_keys: list[str] = []
    shared_reopened_local_bucket_labels: list[str] = []
    locally_resolved_since_previous_red_anchor_bucket_keys: list[str] = []
    locally_resolved_since_previous_red_anchor_bucket_labels: list[str] = []
    newly_reopened_since_previous_red_anchor_bucket_keys: list[str] = []
    newly_reopened_since_previous_red_anchor_bucket_labels: list[str] = []
    if previous_locally_red_anchor is not None:
        previous_locally_red_anchor_bundle_label = str(
            previous_locally_red_anchor.get("bundle_label") or "<none>"
        )
        previous_locally_red_anchor_bucket_keys = [
            str(bucket_key)
            for bucket_key in (
                previous_locally_red_anchor.get("reopened_local_bucket_keys") or []
            )
            if str(bucket_key).strip()
        ]
        previous_locally_red_anchor_bucket_labels = [
            compatibility_target_bucket_label(bucket_key)
            for bucket_key in previous_locally_red_anchor_bucket_keys
        ]
        previous_locally_red_anchor_review_lines = [
            str(line)
            for line in (
                previous_locally_red_anchor.get("reopened_local_review_lines") or []
            )
            if str(line).strip()
        ]
        shared_reopened_local_bucket_keys = [
            bucket_key
            for bucket_key in reopened_local_bucket_keys
            if bucket_key in previous_locally_red_anchor_bucket_keys
        ]
        shared_reopened_local_bucket_labels = [
            compatibility_target_bucket_label(bucket_key)
            for bucket_key in shared_reopened_local_bucket_keys
        ]
        locally_resolved_since_previous_red_anchor_bucket_keys = [
            bucket_key
            for bucket_key in previous_locally_red_anchor_bucket_keys
            if bucket_key not in reopened_local_bucket_keys
        ]
        locally_resolved_since_previous_red_anchor_bucket_labels = [
            compatibility_target_bucket_label(bucket_key)
            for bucket_key in locally_resolved_since_previous_red_anchor_bucket_keys
        ]
        newly_reopened_since_previous_red_anchor_bucket_keys = [
            bucket_key
            for bucket_key in reopened_local_bucket_keys
            if bucket_key not in previous_locally_red_anchor_bucket_keys
        ]
        newly_reopened_since_previous_red_anchor_bucket_labels = [
            compatibility_target_bucket_label(bucket_key)
            for bucket_key in newly_reopened_since_previous_red_anchor_bucket_keys
        ]

        anchor_transition_parts: list[str] = []
        if shared_reopened_local_bucket_labels:
            anchor_transition_parts.append(
                "still reopens " + ", ".join(shared_reopened_local_bucket_labels)
            )
        if locally_resolved_since_previous_red_anchor_bucket_labels:
            anchor_transition_parts.append(
                "no longer reopens "
                + ", ".join(locally_resolved_since_previous_red_anchor_bucket_labels)
            )
        if newly_reopened_since_previous_red_anchor_bucket_labels:
            anchor_transition_parts.append(
                "newly reopens "
                + ", ".join(newly_reopened_since_previous_red_anchor_bucket_labels)
            )
        if anchor_transition_parts:
            previous_locally_red_anchor_summary = (
                f"newest locally red sibling {anchor.get('bundle_label', '<none>')} supersedes earlier locally red anchor "
                f"{previous_locally_red_anchor_bundle_label}: "
                + "; ".join(anchor_transition_parts)
            )
            summary += (
                f" and supersedes earlier locally red anchor {previous_locally_red_anchor_bundle_label}"
            )

    status = "newer_local_red_bundle_overrides_earlier_green_siblings"
    if previous_locally_red_anchor is not None and earlier_locally_green_bundle_labels:
        status = (
            "newer_local_red_bundle_overrides_earlier_green_siblings_and_supersedes_earlier_red_anchor"
        )
    elif previous_locally_red_anchor is not None:
        status = "newer_local_red_bundle_supersedes_earlier_red_anchor"

    return {
        "status": status,
        "bundle_label": anchor.get("bundle_label") or "<none>",
        "split_bundle_dir": anchor.get("split_bundle_dir") or "<none>",
        "earlier_locally_green_bundle_labels": earlier_locally_green_bundle_labels,
        "reopened_local_bucket_keys": reopened_local_bucket_keys,
        "reopened_local_bucket_labels": reopened_local_bucket_labels,
        "reopened_local_review_lines": reopened_local_review_lines,
        "previous_locally_red_anchor_bundle_label": previous_locally_red_anchor_bundle_label,
        "previous_locally_red_anchor_bucket_keys": previous_locally_red_anchor_bucket_keys,
        "previous_locally_red_anchor_bucket_labels": previous_locally_red_anchor_bucket_labels,
        "previous_locally_red_anchor_review_lines": previous_locally_red_anchor_review_lines,
        "shared_reopened_local_bucket_keys": shared_reopened_local_bucket_keys,
        "shared_reopened_local_bucket_labels": shared_reopened_local_bucket_labels,
        "locally_resolved_since_previous_red_anchor_bucket_keys": locally_resolved_since_previous_red_anchor_bucket_keys,
        "locally_resolved_since_previous_red_anchor_bucket_labels": locally_resolved_since_previous_red_anchor_bucket_labels,
        "newly_reopened_since_previous_red_anchor_bucket_keys": newly_reopened_since_previous_red_anchor_bucket_keys,
        "newly_reopened_since_previous_red_anchor_bucket_labels": newly_reopened_since_previous_red_anchor_bucket_labels,
        "previous_locally_red_anchor_summary": previous_locally_red_anchor_summary,
        "summary": summary,
        "authority_note": (
            "treat this newer locally red sibling as the current comparison anchor before any "
            "freeze or runtime move"
        ),
    }


def branch_selector_entry_for_surface(report: dict[str, Any], surface: str) -> dict[str, Any] | None:
    for entry in report.get("branch_selector_summary", {}).get("entries") or []:
        if entry.get("surface") == surface:
            return entry
    return None


def summarize_split_bundle_surface_state(
    *,
    state_id: str,
    state_label: str,
    kind: str,
    run_label: str | None = None,
    family_id: str | None = None,
    first_divergence: str | None = None,
    split_value_preview: str | None = None,
) -> dict[str, Any]:
    return {
        "state_id": state_id,
        "state_label": state_label,
        "kind": kind,
        "run_label": run_label,
        "family_id": family_id,
        "first_divergence": first_divergence,
        "split_value_preview": split_value_preview,
    }


def exact_surface_state(*, family_id: str, split_value_preview: str | None = None) -> dict[str, Any]:
    label = f"exact {family_id}"
    if split_value_preview:
        label += f" :: {split_value_preview}"
    return summarize_split_bundle_surface_state(
        state_id=f"exact:{family_id}:{split_value_preview or '<none>'}",
        state_label=label,
        kind="exact",
        family_id=family_id,
        split_value_preview=split_value_preview,
    )


def best_surface_state(
    *,
    run_label: str | None,
    first_divergence: str | None,
    split_value_preview: str | None = None,
) -> dict[str, Any]:
    label = f"best {run_label or '<none>'} ({first_divergence or '<none>'})"
    if split_value_preview:
        label += f" :: {split_value_preview}"
    return summarize_split_bundle_surface_state(
        state_id=(
            f"best:{run_label or '<none>'}:{first_divergence or '<none>'}:{split_value_preview or '<none>'}"
        ),
        state_label=label,
        kind="best",
        run_label=run_label,
        first_divergence=first_divergence,
        split_value_preview=split_value_preview,
    )


def missing_surface_state() -> dict[str, Any]:
    return summarize_split_bundle_surface_state(
        state_id="missing",
        state_label="missing",
        kind="missing",
    )


def split_bundle_surface_state(report: dict[str, Any], surface_key: str) -> dict[str, Any]:
    family = report.get("family_summary") or {}
    cache_reset_family = (report.get("cache_reset") or {}).get("family_summary") or {}
    best_matches = report.get("best_matches") or {}
    cache_reset_best_matches = (report.get("cache_reset") or {}).get("best_matches") or {}
    split = report.get("split") or {}

    if surface_key == "default_order":
        best = best_matches.get("order") or {}
        entry = branch_selector_entry_for_surface(report, "default-order") or {}
        split_value_preview = ", ".join(str(value) for value in (split.get("order") or [])) or None
        if best.get("order_first_divergence") == "none" and entry.get("family_id"):
            return exact_surface_state(
                family_id=str(entry.get("family_id")),
                split_value_preview=split_value_preview,
            )
        if best:
            return best_surface_state(
                run_label=str(best.get("run_label") or "<none>"),
                first_divergence=str(best.get("order_first_divergence") or "<none>"),
                split_value_preview=split_value_preview,
            )
        return missing_surface_state()

    if surface_key == "replay_order":
        replay_order = [str(value) for value in (split.get("replay_order") or []) if str(value)]
        if not replay_order:
            return missing_surface_state()
        replay_preview = ", ".join(replay_order)
        return summarize_split_bundle_surface_state(
            state_id=f"replay-order:{'\x1f'.join(replay_order)}",
            state_label=f"raw qmd replay order :: {replay_preview}",
            kind="raw-local",
            split_value_preview=replay_preview,
        )

    if surface_key == "smart_query_default_alignment":
        qmd_order = [str(value) for value in (split.get("order") or []) if str(value)]
        smart_query_order = [str(value) for value in (split.get("smart_query_order") or []) if str(value)]
        if not qmd_order and not smart_query_order:
            return missing_surface_state()
        smart_query_preview = ", ".join(smart_query_order) or "<none>"
        if qmd_order == smart_query_order:
            return summarize_split_bundle_surface_state(
                state_id=f"smart-query-match:{'\x1f'.join(smart_query_order) or '<none>'}",
                state_label=f"exact smart-query default-order match :: smart-query={smart_query_preview}",
                kind="local-exact",
                split_value_preview=smart_query_preview,
            )
        return summarize_split_bundle_surface_state(
            state_id=f"smart-query-mismatch:{'\x1f'.join(smart_query_order) or '<none>'}",
            state_label=f"mismatch vs smart-query :: smart-query={smart_query_preview}",
            kind="local-mismatch",
            first_divergence=first_divergence(smart_query_order, qmd_order),
            split_value_preview=smart_query_preview,
        )

    if surface_key == "query_document_source":
        exact_family_id = family.get("split_query_document_source_exact_family_id")
        split_value_preview = str(split.get("query_document_source") or "<none>")
        if exact_family_id:
            return exact_surface_state(family_id=str(exact_family_id), split_value_preview=split_value_preview)
        return best_surface_state(
            run_label=None,
            first_divergence=None,
            split_value_preview=split_value_preview,
        )

    if surface_key == "query_document_second_query":
        exact_family_id = family.get("split_query_document_second_query_exact_family_id")
        best = best_matches.get("query_document_second_query") or {}
        if exact_family_id:
            return exact_surface_state(
                family_id=str(exact_family_id),
                split_value_preview=str(best.get("split_value_preview") or "<none>"),
            )
        if best:
            return best_surface_state(
                run_label=str(best.get("run_label") or "<none>"),
                first_divergence=str(best.get("first_divergence") or "<none>"),
                split_value_preview=str(best.get("split_value_preview") or "<none>"),
            )
        return missing_surface_state()

    if surface_key == "revealed_second_typed_query":
        exact_family_id = family.get("split_revealed_second_typed_query_exact_family_id")
        best = best_matches.get("revealed_second_typed_query") or {}
        if exact_family_id:
            return exact_surface_state(
                family_id=str(exact_family_id),
                split_value_preview=str(best.get("split_value_preview") or "<none>"),
            )
        if best:
            return best_surface_state(
                run_label=str(best.get("run_label") or "<none>"),
                first_divergence=str(best.get("first_divergence") or "<none>"),
                split_value_preview=str(best.get("split_value_preview") or "<none>"),
            )
        return missing_surface_state()

    if surface_key == "typed_plan_second_non_hyde_query":
        exact_family_id = family.get("split_typed_plan_second_non_hyde_query_exact_family_id")
        best = best_matches.get("typed_plan_second_non_hyde_query") or {}
        if exact_family_id:
            return exact_surface_state(
                family_id=str(exact_family_id),
                split_value_preview=str(best.get("split_value_preview") or "<none>"),
            )
        if best:
            return best_surface_state(
                run_label=str(best.get("run_label") or "<none>"),
                first_divergence=str(best.get("first_divergence") or "<none>"),
                split_value_preview=str(best.get("split_value_preview") or "<none>"),
            )
        return missing_surface_state()

    if surface_key == "reset_order":
        exact_family_id = cache_reset_family.get("split_reset_order_exact_family_id")
        best = cache_reset_best_matches.get("reset_order") or {}
        split_reset = (report.get("cache_reset") or {}).get("split") or {}
        split_value_preview = ", ".join(str(value) for value in (split_reset.get("reset_order") or [])) or None
        if exact_family_id:
            return exact_surface_state(
                family_id=str(exact_family_id),
                split_value_preview=split_value_preview,
            )
        if best:
            return best_surface_state(
                run_label=str(best.get("run_label") or "<none>"),
                first_divergence=str(best.get("first_divergence") or "<none>"),
                split_value_preview=split_value_preview,
            )
        return missing_surface_state()

    if surface_key == "reset_typed_plan_second_non_hyde_query":
        exact_family_id = cache_reset_family.get("split_reset_typed_plan_second_non_hyde_query_exact_family_id")
        best = cache_reset_best_matches.get("reset_typed_plan_second_non_hyde_query") or {}
        if exact_family_id:
            return exact_surface_state(
                family_id=str(exact_family_id),
                split_value_preview=str(best.get("split_value_preview") or "<none>"),
            )
        if best:
            return best_surface_state(
                run_label=str(best.get("run_label") or "<none>"),
                first_divergence=str(best.get("first_divergence") or "<none>"),
                split_value_preview=str(best.get("split_value_preview") or "<none>"),
            )
        return missing_surface_state()

    raise KeyError(f"unknown split bundle summary surface: {surface_key}")


def summarize_split_bundle_surface_reports(
    reports: list[dict[str, Any]],
    *,
    surface_key: str,
    label: str,
) -> dict[str, Any]:
    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        state = split_bundle_surface_state(report, surface_key)
        state_id = str(state.get("state_id") or "missing")
        if state_id not in grouped_states:
            grouped_states[state_id] = {
                **state,
                "bundle_labels": [],
            }
            ordered_state_ids.append(state_id)
        grouped_states[state_id]["bundle_labels"].append(bundle_label)

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    top_state_bundle_count = 0
    top_states: list[dict[str, Any]] = []
    for state in states:
        bundle_count = len(state.get("bundle_labels") or [])
        if bundle_count > top_state_bundle_count:
            top_state_bundle_count = bundle_count
            top_states = [state]
        elif bundle_count == top_state_bundle_count:
            top_states.append(state)

    dominant_state: dict[str, Any] | None = top_states[0] if len(top_states) == 1 else None
    dominant_state_bundle_count = top_state_bundle_count if dominant_state is not None else 0

    dominant_state_label = None
    dominant_state_label_preview = None
    if dominant_state is not None:
        dominant_state_label = str(dominant_state.get("state_label") or "<none>")
        dominant_state_label_preview = preview_text(dominant_state_label, limit=96) or dominant_state_label

    return {
        "surface_key": surface_key,
        "label": label,
        "states": states,
        "state_count": len(states),
        "bundle_fanout_counts": [len(state.get("bundle_labels") or []) for state in states],
        "dominant_state_label": dominant_state_label,
        "dominant_state_label_preview": dominant_state_label_preview,
        "dominant_state_bundle_count": dominant_state_bundle_count,
        "top_state_bundle_count": top_state_bundle_count,
        "top_state_tie_count": len(top_states) if top_state_bundle_count > 0 else 0,
        "all_bundles_same_state": len(states) == 1,
    }


def render_surface_state_count_summaries(
    surface_summaries: list[dict[str, Any]] | None,
    fallback_labels: list[str] | None = None,
) -> str:
    rendered_parts: list[str] = []
    for summary in surface_summaries or []:
        label = str(summary.get("label") or "<none>")
        state_count = int(summary.get("state_count") or len(summary.get("states") or []))
        state_label = "state" if state_count == 1 else "states"
        bundle_fanout_counts = [
            int(count)
            for count in (summary.get("bundle_fanout_counts") or [])
            if isinstance(count, int) or (isinstance(count, str) and count.strip())
        ]
        dominant_state_label_preview = summary.get("dominant_state_label_preview")
        if isinstance(dominant_state_label_preview, str):
            dominant_state_label_preview = dominant_state_label_preview.strip() or None
        else:
            dominant_state_label_preview = None
        dominant_state_bundle_count = int(summary.get("dominant_state_bundle_count") or 0)
        top_state_bundle_count = int(summary.get("top_state_bundle_count") or dominant_state_bundle_count)
        top_state_tie_count = int(summary.get("top_state_tie_count") or 0)
        rendered = f"{label} ({state_count} {state_label}"
        if state_count > 1 and bundle_fanout_counts:
            rendered += f"; bundle fanout {'/'.join(str(count) for count in bundle_fanout_counts)}"
        if state_count > 1 and dominant_state_label_preview and dominant_state_bundle_count > 0:
            bundle_label = "bundle" if dominant_state_bundle_count == 1 else "bundles"
            rendered += (
                f"; dominant state {dominant_state_label_preview} "
                f"[{dominant_state_bundle_count} {bundle_label}]"
            )
        elif state_count > 1 and top_state_tie_count > 1 and top_state_bundle_count > 0:
            state_tie_label = "state" if top_state_tie_count == 1 else "states"
            bundle_label = "bundle" if top_state_bundle_count == 1 else "bundles"
            rendered += (
                f"; top tie {top_state_tie_count} {state_tie_label} "
                f"[{top_state_bundle_count} {bundle_label} each]"
            )
        rendered += ")"
        rendered_parts.append(rendered)
    if rendered_parts:
        return ", ".join(rendered_parts)
    labels = fallback_labels or []
    return ", ".join(labels) if labels else "<none>"


def normalized_query_branch_value(value: str | None) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return normalize_expansion_step(value)


def summarize_split_bundle_query_two_alignment(reports: list[dict[str, Any]]) -> dict[str, Any]:
    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []
    bundle_summaries: list[dict[str, Any]] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        split = report.get("split") or {}
        request_query = query_document_second_query_from_run(split)
        revealed_query = revealed_second_typed_query_from_run(split)
        typed_plan_query = typed_plan_second_non_hyde_query_from_run(split)

        normalized_request_query = normalized_query_branch_value(request_query)
        normalized_revealed_query = normalized_query_branch_value(revealed_query)
        normalized_typed_plan_query = normalized_query_branch_value(typed_plan_query)

        normalized_values = [
            value
            for value in [
                normalized_request_query,
                normalized_revealed_query,
                normalized_typed_plan_query,
            ]
            if value is not None
        ]
        unique_normalized_values = list(dict.fromkeys(normalized_values))
        internally_aligned = bool(unique_normalized_values) and len(unique_normalized_values) == 1
        aligned_signature = unique_normalized_values[0] if internally_aligned else None
        maintained_query_two_family_state = summarize_split_bundle_query_two_maintained_family_state(report)

        if not normalized_values:
            state_id = "missing"
            state_label = "missing"
        elif internally_aligned:
            state_id = f"aligned:{aligned_signature}"
            state_label = (
                f"aligned {aligned_signature} :: request={request_query or '<none>'}; "
                f"revealed={revealed_query or '<none>'}; typed-plan={typed_plan_query or '<none>'}"
            )
        else:
            state_id = ":".join(
                [
                    "mixed",
                    normalized_request_query or "<none>",
                    normalized_revealed_query or "<none>",
                    normalized_typed_plan_query or "<none>",
                ]
            )
            state_label = (
                "mixed :: "
                f"request={request_query or '<none>'}; revealed={revealed_query or '<none>'}; "
                f"typed-plan={typed_plan_query or '<none>'}"
            )

        bundle_summary = {
            "bundle_label": bundle_label,
            "request_query": request_query,
            "revealed_query": revealed_query,
            "typed_plan_query": typed_plan_query,
            "normalized_request_query": normalized_request_query,
            "normalized_revealed_query": normalized_revealed_query,
            "normalized_typed_plan_query": normalized_typed_plan_query,
            "internally_aligned": internally_aligned,
            "aligned_signature": aligned_signature,
            "maintained_query_two_family_state": maintained_query_two_family_state,
            "state_id": state_id,
            "state_label": state_label,
        }
        bundle_summaries.append(bundle_summary)

        if state_id not in grouped_states:
            grouped_states[state_id] = {
                **bundle_summary,
                "bundle_labels": [],
                "maintained_query_two_family_states": [],
            }
            ordered_state_ids.append(state_id)
        grouped_states[state_id]["bundle_labels"].append(bundle_label)
        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                grouped_states[state_id]["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
    return {
        "bundle_summaries": bundle_summaries,
        "states": states,
        "all_bundles_internally_aligned": all(
            summary.get("internally_aligned", False) for summary in bundle_summaries
        )
        if bundle_summaries
        else False,
        "all_bundles_same_state": len(states) == 1,
        "shared_query_two_state_maintained_family_fanout_present": any(
            state.get("maintained_query_two_family_fanout_present", False) for state in states
        ),
        "non_exact_maintained_query_two_family_state_present": any(
            state.get("non_exact_maintained_query_two_family_state_present", False) for state in states
        ),
    }


def summarize_split_bundle_cache_reset_query_two_alignment(reports: list[dict[str, Any]]) -> dict[str, Any]:
    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []
    bundle_summaries: list[dict[str, Any]] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        cache_reset_split = ((report.get("cache_reset") or {}).get("split") or {})
        request_query = query_document_second_query_from_run(cache_reset_split)
        revealed_query = revealed_second_typed_query_from_run(
            {"revealed_typed_query": cache_reset_split.get("reset_revealed_typed_query") or []}
        )
        typed_plan_query = typed_plan_second_non_hyde_query_from_run(cache_reset_split)

        normalized_request_query = normalized_query_branch_value(request_query)
        normalized_revealed_query = normalized_query_branch_value(revealed_query)
        normalized_typed_plan_query = normalized_query_branch_value(typed_plan_query)

        normalized_values = [
            value
            for value in [
                normalized_request_query,
                normalized_revealed_query,
                normalized_typed_plan_query,
            ]
            if value is not None
        ]
        unique_normalized_values = list(dict.fromkeys(normalized_values))
        internally_aligned = bool(unique_normalized_values) and len(unique_normalized_values) == 1
        aligned_signature = unique_normalized_values[0] if internally_aligned else None

        if normalized_request_query is not None:
            detail_prefix = f"request={request_query or '<none>'}; "
        else:
            detail_prefix = ""

        if not normalized_values:
            state_id = "missing"
            state_label = "missing"
        elif internally_aligned:
            state_id = f"aligned:{aligned_signature}"
            state_label = (
                f"aligned {aligned_signature} :: {detail_prefix}revealed={revealed_query or '<none>'}; "
                f"typed-plan={typed_plan_query or '<none>'}"
            )
        else:
            state_id = ":".join(
                [
                    "mixed",
                    normalized_request_query or "<none>",
                    normalized_revealed_query or "<none>",
                    normalized_typed_plan_query or "<none>",
                ]
            )
            state_label = (
                f"mixed :: {detail_prefix}revealed={revealed_query or '<none>'}; "
                f"typed-plan={typed_plan_query or '<none>'}"
            )

        bundle_summary = {
            "bundle_label": bundle_label,
            "request_query": request_query,
            "revealed_query": revealed_query,
            "typed_plan_query": typed_plan_query,
            "normalized_request_query": normalized_request_query,
            "normalized_revealed_query": normalized_revealed_query,
            "normalized_typed_plan_query": normalized_typed_plan_query,
            "internally_aligned": internally_aligned,
            "aligned_signature": aligned_signature,
            "state_id": state_id,
            "state_label": state_label,
        }
        bundle_summaries.append(bundle_summary)

        if state_id not in grouped_states:
            grouped_states[state_id] = {
                **bundle_summary,
                "bundle_labels": [],
            }
            ordered_state_ids.append(state_id)
        grouped_states[state_id]["bundle_labels"].append(bundle_label)

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    return {
        "bundle_summaries": bundle_summaries,
        "states": states,
        "all_bundles_internally_aligned": all(
            summary.get("internally_aligned", False) for summary in bundle_summaries
        )
        if bundle_summaries
        else False,
        "all_bundles_same_state": len(states) == 1,
    }


def summarize_split_bundle_smart_query_default_alignment(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)

    reports_by_bundle = {
        split_bundle_label_from_report(report): report
        for report in reports
    }

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        smart_query_alignment_state = split_bundle_surface_state(report, "smart_query_default_alignment")
        smart_query_alignment_state_id = str(smart_query_alignment_state.get("state_id") or "missing")
        query_document_source_state = split_bundle_surface_state(report, "query_document_source")
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )
        maintained_default_order_state = split_bundle_surface_state(report, "default_order")
        runtime_env_state = split_bundle_runtime_env_state(report)

        if smart_query_alignment_state_id not in grouped_states:
            grouped_states[smart_query_alignment_state_id] = {
                "smart_query_alignment_state_id": smart_query_alignment_state_id,
                "smart_query_alignment_state_label": str(
                    smart_query_alignment_state.get("state_label") or "missing"
                ),
                "smart_query_alignment_split_value_preview": str(
                    smart_query_alignment_state.get("split_value_preview") or "<none>"
                ),
                "smart_query_alignment_kind": str(
                    smart_query_alignment_state.get("kind") or "missing"
                ),
                "bundle_labels": [],
                "default_order_states": [],
                "replay_order_states": [],
                "maintained_default_order_states": [],
                "reset_order_states": [],
                "maintained_reset_order_states": [],
                "runtime_env_states": [],
                "query_document_source_states": [],
                "query_two_states": [],
                "maintained_query_two_family_states": [],
                "maintained_query_two_family_identity_states": [],
                "all_bundles_same_default_order_state": True,
                "all_bundles_same_query_two_state": True,
            }
            ordered_state_ids.append(smart_query_alignment_state_id)

        state = grouped_states[smart_query_alignment_state_id]
        state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            state["default_order_states"],
            split_bundle_direct_order_state((report.get("split") or {}).get("order") or []),
            bundle_label,
        )
        append_bundle_state(
            state["replay_order_states"],
            split_bundle_direct_order_state((report.get("split") or {}).get("replay_order") or []),
            bundle_label,
        )
        if str(maintained_default_order_state.get("state_id") or "missing") != "missing":
            append_bundle_state(
                state["maintained_default_order_states"],
                maintained_default_order_state,
                bundle_label,
            )
        append_bundle_state(
            state["reset_order_states"],
            split_bundle_direct_order_state(
                ((report.get("cache_reset") or {}).get("split") or {}).get("reset_order") or []
            ),
            bundle_label,
        )
        maintained_reset_order_state = split_bundle_surface_state(report, "reset_order")
        if str(maintained_reset_order_state.get("state_id") or "missing") != "missing":
            append_bundle_state(
                state["maintained_reset_order_states"],
                maintained_reset_order_state,
                bundle_label,
            )
        if str(runtime_env_state.get("state_id") or "missing") != "missing":
            append_bundle_state(
                state["runtime_env_states"],
                runtime_env_state,
                bundle_label,
            )
        if str(query_document_source_state.get("state_id") or "missing") != "missing":
            append_bundle_state(
                state["query_document_source_states"],
                query_document_source_state,
                bundle_label,
            )

        query_two_states = state["query_two_states"]
        existing_query_two_state = next(
            (
                item
                for item in query_two_states
                if str(item.get("state_id") or "missing") == query_two_state_id
            ),
            None,
        )
        if existing_query_two_state is None:
            existing_query_two_state = {
                "state_id": query_two_state_id,
                "state_label": str(query_two_state.get("state_label") or "missing"),
                "bundle_labels": [],
            }
            query_two_states.append(existing_query_two_state)
        existing_query_two_state["bundle_labels"].append(bundle_label)

        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )
            append_bundle_state(
                state["maintained_query_two_family_identity_states"],
                maintained_query_two_family_identity_state(maintained_query_two_family_state),
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        state["all_bundles_same_default_order_state"] = len(state.get("default_order_states") or []) == 1
        maintained_default_order_states = state.get("maintained_default_order_states") or []
        state["has_maintained_default_order_annotations"] = bool(maintained_default_order_states)
        state["all_bundles_same_maintained_default_order_state"] = (
            len(maintained_default_order_states) <= 1
        )
        state["maintained_default_order_fanout_present"] = len(maintained_default_order_states) > 1
        state["exact_maintained_default_order_state_present"] = any(
            str(maintained_default_order_state.get("kind") or "") == "exact"
            or (
                str(maintained_default_order_state.get("kind") or "") == "best"
                and str(maintained_default_order_state.get("first_divergence") or "") == "none"
            )
            for maintained_default_order_state in maintained_default_order_states
        )
        state["non_exact_maintained_default_order_state_present"] = any(
            not (
                str(maintained_default_order_state.get("kind") or "") == "exact"
                or (
                    str(maintained_default_order_state.get("kind") or "") == "best"
                    and str(maintained_default_order_state.get("first_divergence") or "") == "none"
                )
            )
            for maintained_default_order_state in maintained_default_order_states
        )
        state["all_bundles_same_query_two_state"] = len(state.get("query_two_states") or []) == 1
        replay_order_states = state.get("replay_order_states") or []
        state["has_non_missing_replay_order_state"] = any(
            str(order_state.get("state_id") or "missing") != "missing"
            for order_state in replay_order_states
        )
        state["all_bundles_same_replay_order_state"] = (
            state.get("has_non_missing_replay_order_state", False)
            and len(replay_order_states) == 1
        )
        reset_order_states = state.get("reset_order_states") or []
        state["has_non_missing_reset_order_state"] = any(
            str(order_state.get("state_id") or "missing") != "missing"
            for order_state in reset_order_states
        )
        state["all_bundles_same_reset_order_state"] = (
            state.get("has_non_missing_reset_order_state", False)
            and len(reset_order_states) == 1
        )
        state["reset_order_fanout_present"] = len(reset_order_states) > 1
        maintained_reset_order_states = state.get("maintained_reset_order_states") or []
        state["has_maintained_reset_order_annotations"] = bool(maintained_reset_order_states)
        state["all_bundles_same_maintained_reset_order_state"] = (
            len(maintained_reset_order_states) <= 1
        )
        state["maintained_reset_order_fanout_present"] = len(maintained_reset_order_states) > 1
        state["exact_maintained_reset_order_state_present"] = any(
            str(maintained_reset_order_state.get("kind") or "") == "exact"
            or (
                str(maintained_reset_order_state.get("kind") or "") == "best"
                and str(maintained_reset_order_state.get("first_divergence") or "") == "none"
            )
            for maintained_reset_order_state in maintained_reset_order_states
        )
        state["non_exact_maintained_reset_order_state_present"] = any(
            not (
                str(maintained_reset_order_state.get("kind") or "") == "exact"
                or (
                    str(maintained_reset_order_state.get("kind") or "") == "best"
                    and str(maintained_reset_order_state.get("first_divergence") or "") == "none"
                )
            )
            for maintained_reset_order_state in maintained_reset_order_states
        )
        runtime_env_states = state.get("runtime_env_states") or []
        state["has_non_missing_runtime_env_state"] = any(
            str(runtime_env_state.get("state_id") or "missing") != "missing"
            for runtime_env_state in runtime_env_states
        )
        state["all_bundles_same_runtime_env_state"] = (
            state.get("has_non_missing_runtime_env_state", False)
            and len(runtime_env_states) == 1
        )
        query_document_source_states = state.get("query_document_source_states") or []
        state["has_non_missing_query_document_source_state"] = any(
            str(query_document_source_state.get("state_id") or "missing") != "missing"
            for query_document_source_state in query_document_source_states
        )
        state["all_bundles_same_query_document_source_state"] = (
            state.get("has_non_missing_query_document_source_state", False)
            and len(query_document_source_states) == 1
        )
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
        maintained_family_identity_states = state.get("maintained_query_two_family_identity_states") or []
        state["has_maintained_query_two_family_identity_annotations"] = bool(
            maintained_family_identity_states
        )
        state["all_bundles_same_maintained_query_two_family_identity_state"] = (
            len(maintained_family_identity_states) <= 1
        )
        state["non_exact_maintained_query_two_family_identity_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_identity_states
        )
        state["query_two_fanout_present"] = not state.get("all_bundles_same_query_two_state", False)
        state["query_two_fanout_with_stable_reset_order_present"] = (
            state.get("query_two_fanout_present", False)
            and state.get("all_bundles_same_reset_order_state", False)
        )
        state["query_two_fanout_with_stable_replay_order_present"] = (
            state.get("query_two_fanout_present", False)
            and state.get("all_bundles_same_replay_order_state", False)
        )
        matching_smart_query_default_replay_order_bundle_labels = {
            str(bundle_label)
            for replay_order_state in replay_order_states
            if str(replay_order_state.get("state_label") or "<none>")
            == str(state.get("smart_query_alignment_split_value_preview") or "<none>")
            for bundle_label in (replay_order_state.get("bundle_labels") or [])
        }
        matching_smart_query_default_reset_order_bundle_labels = {
            str(bundle_label)
            for reset_order_state in reset_order_states
            if str(reset_order_state.get("state_label") or "<none>")
            == str(state.get("smart_query_alignment_split_value_preview") or "<none>")
            for bundle_label in (reset_order_state.get("bundle_labels") or [])
        }
        exact_smart_query_replay_alignment_bundle_labels: set[str] = set()
        for bundle_label in state.get("bundle_labels") or []:
            split = (reports_by_bundle.get(str(bundle_label)) or {}).get("split") or {}
            replay_order = split.get("replay_order") or []
            smart_query_replay_order = split.get("smart_query_replay_order") or []
            if replay_order and smart_query_replay_order and first_divergence(
                replay_order,
                smart_query_replay_order,
            ) == "none":
                exact_smart_query_replay_alignment_bundle_labels.add(str(bundle_label))
        state["query_two_fanout_with_replay_order_matching_smart_query_default_order_present"] = (
            state.get("query_two_fanout_with_stable_replay_order_present", False)
            and bool(matching_smart_query_default_replay_order_bundle_labels)
        )
        state["query_two_fanout_with_reset_order_matching_smart_query_default_order_present"] = (
            state.get("query_two_fanout_with_stable_reset_order_present", False)
            and bool(matching_smart_query_default_reset_order_bundle_labels)
        )
        state[
            "query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present"
        ] = (
            state.get("query_two_fanout_present", False)
            and bool(
                matching_smart_query_default_replay_order_bundle_labels
                & matching_smart_query_default_reset_order_bundle_labels
            )
        )
        state["matching_smart_query_default_reset_order_bundle_labels"] = sorted(
            matching_smart_query_default_reset_order_bundle_labels
        )
        state["exact_smart_query_replay_alignment_bundle_labels"] = sorted(
            exact_smart_query_replay_alignment_bundle_labels
        )
        state[
            "exact_smart_query_replay_alignment_with_reset_snapback_bundle_labels"
        ] = sorted(
            exact_smart_query_replay_alignment_bundle_labels
            & matching_smart_query_default_reset_order_bundle_labels
        )
        state["query_two_fanout_with_exact_smart_query_replay_alignment_present"] = (
            state.get("query_two_fanout_present", False)
            and state.get("smart_query_alignment_kind") == "local-exact"
            and bool(exact_smart_query_replay_alignment_bundle_labels)
        )
        state[
            "exact_smart_query_default_and_replay_alignment_with_reset_snapback_present"
        ] = (
            state.get("smart_query_alignment_kind") == "local-exact"
            and bool(
                state.get(
                    "exact_smart_query_replay_alignment_with_reset_snapback_bundle_labels", []
                )
            )
        )
        state[
            "exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_present"
        ] = (
            state.get(
                "exact_smart_query_default_and_replay_alignment_with_reset_snapback_present",
                False,
            )
            and state.get("has_maintained_reset_order_annotations", False)
            and not state.get("exact_maintained_reset_order_state_present", False)
        )
        state["non_exact_smart_query_alignment_with_reset_snapback_present"] = (
            state.get("smart_query_alignment_kind") != "local-exact"
            and bool(state.get("matching_smart_query_default_reset_order_bundle_labels", []))
        )
        state[
            "non_exact_smart_query_alignment_with_reset_snapback_and_without_exact_smart_query_replay_alignment_present"
        ] = (
            state.get(
                "non_exact_smart_query_alignment_with_reset_snapback_present",
                False,
            )
            and not bool(state.get("exact_smart_query_replay_alignment_bundle_labels", []))
        )
        state[
            "non_exact_smart_query_alignment_with_exact_smart_query_replay_alignment_present"
        ] = (
            state.get("smart_query_alignment_kind") != "local-exact"
            and bool(state.get("exact_smart_query_replay_alignment_bundle_labels", []))
        )
        state["query_two_fanout_with_stable_runtime_env_state_present"] = (
            state.get("query_two_fanout_present", False)
            and state.get("all_bundles_same_runtime_env_state", False)
        )
        state["shared_query_document_source_across_query_two_fanout_present"] = (
            state.get("query_two_fanout_present", False)
            and state.get("all_bundles_same_query_document_source_state", False)
        )
        state["query_two_fanout_with_stable_reset_order_and_non_exact_maintained_query_two_family_state_present"] = (
            state.get("query_two_fanout_with_stable_reset_order_present", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
        )
        state["shared_maintained_query_two_family_across_query_two_fanout_present"] = (
            state.get("query_two_fanout_present", False)
            and state.get("has_maintained_query_two_family_identity_annotations", False)
            and state.get("all_bundles_same_maintained_query_two_family_identity_state", False)
        )
        state["shared_non_exact_maintained_query_two_family_across_query_two_fanout_present"] = (
            state.get("shared_maintained_query_two_family_across_query_two_fanout_present", False)
            and state.get("non_exact_maintained_query_two_family_identity_state_present", False)
        )
        state["shared_exact_maintained_query_two_family_across_query_two_fanout_present"] = (
            state.get("shared_maintained_query_two_family_across_query_two_fanout_present", False)
            and not state.get("shared_non_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state["shared_query_document_source_and_shared_maintained_query_two_family_across_query_two_fanout_present"] = (
            state.get("shared_query_document_source_across_query_two_fanout_present", False)
            and state.get("shared_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state["shared_query_document_source_and_shared_non_exact_maintained_query_two_family_across_query_two_fanout_present"] = (
            state.get(
                "shared_query_document_source_and_shared_maintained_query_two_family_across_query_two_fanout_present",
                False,
            )
            and state.get("shared_non_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state["shared_query_document_source_and_shared_exact_maintained_query_two_family_across_query_two_fanout_present"] = (
            state.get(
                "shared_query_document_source_and_shared_maintained_query_two_family_across_query_two_fanout_present",
                False,
            )
            and state.get("shared_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state[
            "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_present"
        ] = (
            state.get(
                "query_two_fanout_with_reset_order_matching_smart_query_default_order_present",
                False,
            )
            and state.get("shared_query_document_source_across_query_two_fanout_present", False)
        )
        state[
            "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_present",
                False,
            )
            and state.get("shared_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state[
            "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_non_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_maintained_query_two_family_state_present",
                False,
            )
            and state.get("shared_non_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state[
            "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_maintained_query_two_family_state_present",
                False,
            )
            and state.get("shared_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state["query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present"] = (
            state.get("query_two_fanout_with_stable_reset_order_present", False)
            and state.get("shared_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state["query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present"] = (
            state.get(
                "query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present",
                False,
            )
            and state.get("shared_non_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state["query_two_fanout_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"] = (
            state.get(
                "query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present",
                False,
            )
            and state.get("shared_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state["query_two_fanout_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present"] = (
            state.get("query_two_fanout_with_stable_runtime_env_state_present", False)
            and state.get("shared_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state["query_two_fanout_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present"] = (
            state.get(
                "query_two_fanout_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present",
                False,
            )
            and state.get("shared_non_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state["query_two_fanout_with_stable_runtime_env_state_and_shared_exact_maintained_query_two_family_state_present"] = (
            state.get(
                "query_two_fanout_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present",
                False,
            )
            and state.get("shared_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state["shared_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_present"] = (
            state.get("shared_maintained_query_two_family_across_query_two_fanout_present", False)
            and not state.get("query_two_fanout_with_stable_reset_order_present", False)
        )
        state["shared_exact_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_present"] = (
            state.get("shared_exact_maintained_query_two_family_across_query_two_fanout_present", False)
            and not state.get("query_two_fanout_with_stable_reset_order_present", False)
        )
        state[
            "shared_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "shared_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_present",
                False,
            )
            and not state.get("shared_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_present"
        ] = (
            state.get("smart_query_alignment_kind") == "local-exact"
            and state.get("query_two_fanout_present", False)
            and state.get("has_maintained_default_order_annotations", False)
            and not state.get("exact_maintained_default_order_state_present", False)
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_present",
                False,
            )
            and state.get("query_two_fanout_with_stable_reset_order_present", False)
            and state.get("shared_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_present",
                False,
            )
            and state.get("query_two_fanout_with_stable_runtime_env_state_present", False)
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present",
                False,
            )
            and state.get(
                "shared_non_exact_maintained_query_two_family_across_query_two_fanout_present",
                False,
            )
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present",
                False,
            )
            and state.get(
                "shared_exact_maintained_query_two_family_across_query_two_fanout_present",
                False,
            )
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present",
                False,
            )
            and state.get(
                "shared_maintained_query_two_family_across_query_two_fanout_present",
                False,
            )
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present",
                False,
            )
            and state.get("query_two_fanout_with_stable_reset_order_present", False)
            and state.get(
                "shared_exact_maintained_query_two_family_across_query_two_fanout_present",
                False,
            )
        )
        state["exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_present"] = (
            state.get("smart_query_alignment_kind") == "local-exact"
            and state.get("query_two_fanout_with_stable_runtime_env_state_present", False)
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_present",
                False,
            )
            and state.get(
                "query_two_fanout_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present",
                False,
            )
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_and_shared_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_present",
                False,
            )
            and state.get(
                "query_two_fanout_with_stable_runtime_env_state_and_shared_exact_maintained_query_two_family_state_present",
                False,
            )
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_present",
                False,
            )
            and state.get(
                "query_two_fanout_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present",
                False,
            )
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_present",
                False,
            )
            and state.get(
                "query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present",
                False,
            )
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_without_exact_maintained_reset_order_state_present"
        ] = (
            state.get("smart_query_alignment_kind") == "local-exact"
            and state.get(
                "query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present",
                False,
            )
            and state.get("has_maintained_reset_order_annotations", False)
            and not state.get("exact_maintained_reset_order_state_present", False)
        )
        state[
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_exact_smart_query_replay_alignment_present"
        ] = (
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_present",
                False,
            )
            and state.get("query_two_fanout_with_exact_smart_query_replay_alignment_present", False)
        )
        state["exact_match_present"] = state.get("smart_query_alignment_kind") == "local-exact"

    exact_match_present = any(state.get("exact_match_present", False) for state in states)
    shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present = any(
        state.get("query_two_fanout_with_stable_reset_order_present", False)
        for state in states
    )
    shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_present = any(
        state.get("shared_maintained_query_two_family_across_query_two_fanout_present", False)
        for state in states
    )
    shared_smart_query_alignment_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present = any(
        state.get("shared_non_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        for state in states
    )
    shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present = any(
        state.get("shared_exact_maintained_query_two_family_across_query_two_fanout_present", False)
        for state in states
    )
    shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present = any(
        state.get(
            "query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present",
            False,
        )
        for state in states
    )
    shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present = any(
        state.get(
            "query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present",
            False,
        )
        for state in states
    )
    shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present = any(
        state.get(
            "query_two_fanout_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present",
            False,
        )
        for state in states
    )
    shared_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_present = any(
        state.get("query_two_fanout_with_stable_runtime_env_state_present", False)
        for state in states
    )
    shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present = any(
        state.get(
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present",
            False,
        )
        for state in states
    )
    shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_stable_reset_order_present = any(
        state.get(
            "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present",
            False,
        )
        and state.get("query_two_fanout_with_stable_reset_order_present", False)
        for state in states
    )
    shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_replay_and_reset_order_matching_smart_query_default_order_present = (
        any(
            state.get("exact_match_present", False)
            and state.get(
                "query_two_fanout_with_replay_order_matching_smart_query_default_order_present",
                False,
            )
            for state in states
        )
        and any(
            state.get(
                "query_two_fanout_with_reset_order_matching_smart_query_default_order_present",
                False,
            )
            for state in states
        )
        and not any(
            state.get("exact_match_present", False)
            and state.get(
                "query_two_fanout_with_replay_order_matching_smart_query_default_order_present",
                False,
            )
            and state.get(
                "query_two_fanout_with_reset_order_matching_smart_query_default_order_present",
                False,
            )
            for state in states
        )
    )
    shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_reset_order_matching_smart_query_default_order_present = (
        any(
            state.get("exact_match_present", False) and state.get("query_two_fanout_present", False)
            for state in states
        )
        and any(
            state.get(
                "query_two_fanout_with_reset_order_matching_smart_query_default_order_present",
                False,
            )
            for state in states
        )
        and not any(
            state.get("exact_match_present", False)
            and state.get(
                "query_two_fanout_with_reset_order_matching_smart_query_default_order_present",
                False,
            )
            for state in states
        )
    )
    shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_and_separate_non_exact_reset_snapback_present = (
        any(
            state.get(
                "exact_smart_query_default_and_replay_alignment_with_reset_snapback_present",
                False,
            )
            for state in states
        )
        and any(
            state.get(
                "non_exact_smart_query_alignment_with_reset_snapback_and_without_exact_smart_query_replay_alignment_present",
                False,
            )
            for state in states
        )
    )
    shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_present = any(
        state.get(
            "exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_present",
            False,
        )
        for state in states
    )
    shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_and_separate_non_exact_reset_snapback_present = (
        shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_present
        and any(
            state.get(
                "non_exact_smart_query_alignment_with_reset_snapback_and_without_exact_smart_query_replay_alignment_present",
                False,
            )
            for state in states
        )
    )
    shared_exact_smart_query_default_alignment_with_separate_non_exact_smart_query_replay_alignment_present = (
        any(
            state.get("exact_match_present", False)
            and state.get("query_two_fanout_present", False)
            and not state.get(
                "query_two_fanout_with_exact_smart_query_replay_alignment_present",
                False,
            )
            for state in states
        )
        and any(
            state.get(
                "non_exact_smart_query_alignment_with_exact_smart_query_replay_alignment_present",
                False,
            )
            and state.get("query_two_fanout_present", False)
            for state in states
        )
        and not any(
            state.get("exact_match_present", False)
            and state.get("query_two_fanout_with_exact_smart_query_replay_alignment_present", False)
            for state in states
        )
    )
    shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_exact_maintained_default_order_state_present = (
        any(
            state.get("exact_match_present", False) and state.get("query_two_fanout_present", False)
            for state in states
        )
        and any(
            state.get("query_two_fanout_present", False)
            and state.get("exact_maintained_default_order_state_present", False)
            for state in states
        )
        and not any(
            state.get("exact_match_present", False)
            and state.get("query_two_fanout_present", False)
            and state.get("exact_maintained_default_order_state_present", False)
            for state in states
        )
    )
    shared_smart_query_alignment_exact_match_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_and_separate_exact_maintained_default_order_state_present = (
        any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present",
                False,
            )
            for state in states
        )
        and any(
            state.get("query_two_fanout_present", False)
            and state.get("exact_maintained_default_order_state_present", False)
            for state in states
        )
    )
    return {
        "states": states,
        "exact_match_present": exact_match_present,
        "partial_exact_match_present": exact_match_present and any(
            not state.get("exact_match_present", False) for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_present": any(
            not state.get("all_bundles_same_query_two_state", False) for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present": shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present,
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_present": shared_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_present,
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_stable_runtime_env_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_stable_runtime_env_state_and_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_and_shared_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present": shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present,
        "shared_smart_query_alignment_query_two_fanout_with_replay_order_matching_smart_query_default_order_present": any(
            state.get("exact_match_present", False)
            and state.get(
                "query_two_fanout_with_replay_order_matching_smart_query_default_order_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_exact_smart_query_replay_alignment_present": any(
            state.get("exact_match_present", False)
            and state.get(
                "query_two_fanout_with_exact_smart_query_replay_alignment_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_present": any(
            state.get(
                "query_two_fanout_with_reset_order_matching_smart_query_default_order_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_replay_and_reset_order_matching_smart_query_default_order_present": shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_replay_and_reset_order_matching_smart_query_default_order_present,
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_reset_order_matching_smart_query_default_order_present": shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_reset_order_matching_smart_query_default_order_present,
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_exact_maintained_default_order_state_present": shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_exact_maintained_default_order_state_present,
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_and_separate_exact_maintained_default_order_state_present": shared_smart_query_alignment_exact_match_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_and_separate_exact_maintained_default_order_state_present,
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_without_exact_maintained_reset_order_state_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_without_exact_maintained_reset_order_state_present",
                False,
            )
            for state in states
        ),
        "shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_present": any(
            state.get(
                "exact_smart_query_default_and_replay_alignment_with_reset_snapback_present",
                False,
            )
            for state in states
        ),
        "shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_present": shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_present,
        "shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_and_separate_non_exact_reset_snapback_present": shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_and_separate_non_exact_reset_snapback_present,
        "shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_and_separate_non_exact_reset_snapback_present": shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_and_separate_non_exact_reset_snapback_present,
        "shared_exact_smart_query_default_alignment_with_separate_non_exact_smart_query_replay_alignment_present": shared_exact_smart_query_default_alignment_with_separate_non_exact_smart_query_replay_alignment_present,
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_exact_smart_query_replay_alignment_present": any(
            state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_with_exact_smart_query_replay_alignment_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_state_present": any(
            state.get("shared_query_document_source_across_query_two_fanout_present", False)
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_query_document_source_state_present": any(
            state.get(
                "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_query_document_source_and_shared_maintained_query_two_family_state_present": any(
            state.get(
                "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_query_document_source_and_shared_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_query_document_source_and_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "shared_query_document_source_and_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_and_shared_maintained_query_two_family_state_present": any(
            state.get(
                "shared_query_document_source_and_shared_maintained_query_two_family_across_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_and_shared_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "shared_query_document_source_and_shared_non_exact_maintained_query_two_family_across_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_and_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "shared_query_document_source_and_shared_exact_maintained_query_two_family_across_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "query_two_fanout_with_stable_reset_order_and_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_maintained_query_two_family_fanout_present": any(
            state.get("maintained_query_two_family_fanout_present", False) for state in states
        ),
        "smart_query_alignment_non_exact_maintained_query_two_family_state_present": any(
            state.get("non_exact_maintained_query_two_family_state_present", False)
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_present": shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_present,
        "shared_smart_query_alignment_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present": shared_smart_query_alignment_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present,
        "shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present": shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present,
        "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present": shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present,
        "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present": shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present,
        "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present": shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present,
        "shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_without_stable_reset_order_present": (
            shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present
            and not shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present
        ),
        "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_present": (
            shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_present
            and not shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present
        ),
        "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present": (
            shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_present
            and not shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present
            and not shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present": any(
            state.get("exact_match_present", False)
            and state.get(
                "shared_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_maintained_query_two_family_states_present": (
            shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present
            and shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_present
            and not shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present
        ),
        "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_non_exact_maintained_query_two_family_states_present": (
            shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present
            and shared_smart_query_alignment_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present
            and not shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present
        ),
        "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_exact_maintained_query_two_family_states_present": (
            shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present
            and shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present
            and not shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present
        ),
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_separate_stable_reset_order_present": (
            shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present
            and shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present
            and not shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_stable_reset_order_present
        ),
    }


def summarize_split_bundle_default_order_query_two_correlation(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        default_order_state = split_bundle_surface_state(report, "default_order")
        default_order_state_id = str(default_order_state.get("state_id") or "missing")
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )

        if default_order_state_id not in grouped_states:
            grouped_states[default_order_state_id] = {
                "default_order_state_id": default_order_state_id,
                "default_order_state_label": str(default_order_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "query_two_states": [],
                "maintained_query_two_family_states": [],
                "all_bundles_same_query_two_state": True,
            }
            ordered_state_ids.append(default_order_state_id)

        state = grouped_states[default_order_state_id]
        state["bundle_labels"].append(bundle_label)

        query_two_states = state["query_two_states"]
        existing_query_two_state = next(
            (
                item
                for item in query_two_states
                if str(item.get("state_id") or "missing") == query_two_state_id
            ),
            None,
        )
        if existing_query_two_state is None:
            existing_query_two_state = {
                "state_id": query_two_state_id,
                "state_label": str(query_two_state.get("state_label") or "missing"),
                "bundle_labels": [],
            }
            query_two_states.append(existing_query_two_state)
        existing_query_two_state["bundle_labels"].append(bundle_label)

        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        state["all_bundles_same_query_two_state"] = len(state.get("query_two_states") or []) == 1
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )

    return {
        "states": states,
        "shared_default_order_state_fanout_present": any(
            not state.get("all_bundles_same_query_two_state", False) for state in states
        ),
        "shared_default_order_state_maintained_query_two_family_fanout_present": any(
            state.get("maintained_query_two_family_fanout_present", False) for state in states
        ),
        "default_order_non_exact_maintained_query_two_family_state_present": any(
            state.get("non_exact_maintained_query_two_family_state_present", False) for state in states
        ),
    }


def summarize_split_bundle_default_order_query_two_reset_order_correlation(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        default_order_state = split_bundle_surface_state(report, "default_order")
        default_order_state_id = str(default_order_state.get("state_id") or "missing")
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )
        maintained_query_two_family_identity = maintained_query_two_family_identity_state(
            maintained_query_two_family_state
        )
        reset_order_state = split_bundle_direct_order_state(
            (((report.get("cache_reset") or {}).get("split") or {}).get("reset_order") or [])
        )

        if default_order_state_id not in grouped_states:
            grouped_states[default_order_state_id] = {
                "default_order_state_id": default_order_state_id,
                "default_order_state_label": str(default_order_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "query_two_states": [],
                "maintained_query_two_family_states": [],
                "maintained_query_two_family_identity_states": [],
            }
            ordered_state_ids.append(default_order_state_id)

        state = grouped_states[default_order_state_id]
        state["bundle_labels"].append(bundle_label)

        query_two_states = state["query_two_states"]
        existing_query_two_state = next(
            (
                item
                for item in query_two_states
                if str(item.get("state_id") or "missing") == query_two_state_id
            ),
            None,
        )
        if existing_query_two_state is None:
            existing_query_two_state = {
                "state_id": query_two_state_id,
                "state_label": str(query_two_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "reset_order_states": [],
                "maintained_query_two_family_states": [],
            }
            query_two_states.append(existing_query_two_state)
        existing_query_two_state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            existing_query_two_state["reset_order_states"],
            reset_order_state,
            bundle_label,
        )

        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                existing_query_two_state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )
            append_bundle_state(
                state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )
            append_bundle_state(
                state["maintained_query_two_family_identity_states"],
                maintained_query_two_family_identity,
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        query_two_states = state.get("query_two_states") or []
        for query_two_state in query_two_states:
            maintained_family_states = query_two_state.get("maintained_query_two_family_states") or []
            query_two_state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
            query_two_state["all_bundles_same_maintained_query_two_family_state"] = (
                len(maintained_family_states) <= 1
            )
            query_two_state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
            query_two_state["non_exact_maintained_query_two_family_state_present"] = any(
                not family_state.get("all_surfaces_exact", False)
                for family_state in maintained_family_states
            )
        state["query_two_fanout_present"] = len(query_two_states) > 1
        unique_reset_order_state_ids = {
            str(reset_order_state.get("state_id") or "missing")
            for query_two_state in query_two_states
            for reset_order_state in (query_two_state.get("reset_order_states") or [])
        }
        state["reset_order_fanout_present"] = len(unique_reset_order_state_ids) > 1
        state["query_two_reset_order_fanout_present"] = (
            state.get("query_two_fanout_present", False)
            and state.get("reset_order_fanout_present", False)
        )
        state["all_query_two_states_single_reset_order"] = all(
            len(query_two_state.get("reset_order_states") or []) <= 1
            for query_two_state in query_two_states
        )
        unique_query_two_reset_order_state_ids = {
            str((query_two_state.get("reset_order_states") or [{}])[0].get("state_id") or "missing")
            for query_two_state in query_two_states
            if len(query_two_state.get("reset_order_states") or []) == 1
        }
        state["distinct_reset_order_per_query_two_state"] = state.get(
            "all_query_two_states_single_reset_order",
            False,
        ) and len(unique_query_two_reset_order_state_ids) == len(query_two_states)
        state["query_two_reset_order_coupled"] = (
            state.get("query_two_fanout_present", False)
            and state.get("reset_order_fanout_present", False)
            and state.get("distinct_reset_order_per_query_two_state", False)
        )
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
        maintained_family_identity_states = state.get("maintained_query_two_family_identity_states") or []
        state["has_maintained_query_two_family_identity_annotations"] = bool(
            maintained_family_identity_states
        )
        state["all_bundles_same_maintained_query_two_family_identity_state"] = (
            len(maintained_family_identity_states) <= 1
        )
        state["non_exact_maintained_query_two_family_identity_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_identity_states
        )
        state["query_two_reset_order_fanout_with_shared_maintained_query_two_family_state_present"] = (
            state.get("query_two_reset_order_fanout_present", False)
            and state.get("has_maintained_query_two_family_identity_annotations", False)
            and state.get("all_bundles_same_maintained_query_two_family_identity_state", False)
        )
        state[
            "query_two_reset_order_fanout_with_shared_non_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "query_two_reset_order_fanout_with_shared_maintained_query_two_family_state_present",
                False,
            )
            and state.get("non_exact_maintained_query_two_family_identity_state_present", False)
        )
        state[
            "query_two_reset_order_fanout_with_shared_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "query_two_reset_order_fanout_with_shared_maintained_query_two_family_state_present",
                False,
            )
            and not state.get("non_exact_maintained_query_two_family_identity_state_present", False)
        )
        state["query_two_reset_order_fanout_with_non_exact_maintained_query_two_family_state_present"] = (
            state.get("query_two_reset_order_fanout_present", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
        )
        state["query_two_reset_order_coupled_with_shared_maintained_query_two_family_state_present"] = (
            state.get("query_two_reset_order_coupled", False)
            and state.get("has_maintained_query_two_family_identity_annotations", False)
            and state.get("all_bundles_same_maintained_query_two_family_identity_state", False)
        )
        state[
            "query_two_reset_order_coupled_with_shared_non_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "query_two_reset_order_coupled_with_shared_maintained_query_two_family_state_present",
                False,
            )
            and state.get("non_exact_maintained_query_two_family_identity_state_present", False)
        )
        state[
            "query_two_reset_order_coupled_with_shared_exact_maintained_query_two_family_state_present"
        ] = (
            state.get(
                "query_two_reset_order_coupled_with_shared_maintained_query_two_family_state_present",
                False,
            )
            and not state.get("non_exact_maintained_query_two_family_identity_state_present", False)
        )
        state["query_two_reset_order_coupled_with_non_exact_maintained_query_two_family_state_present"] = (
            state.get("query_two_reset_order_coupled", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
        )

    return {
        "states": states,
        "shared_default_order_state_query_two_reset_order_fanout_present": any(
            state.get("query_two_reset_order_fanout_present", False) for state in states
        ),
        "shared_default_order_state_query_two_reset_order_coupled_present": any(
            state.get("query_two_reset_order_coupled", False) for state in states
        ),
        "shared_default_order_state_query_two_reset_order_fanout_with_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "query_two_reset_order_fanout_with_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_default_order_state_query_two_reset_order_fanout_with_shared_maintained_query_two_family_state_present": any(
            state.get(
                "query_two_reset_order_fanout_with_shared_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_default_order_state_query_two_reset_order_fanout_with_shared_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "query_two_reset_order_fanout_with_shared_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_default_order_state_query_two_reset_order_fanout_with_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "query_two_reset_order_fanout_with_shared_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_default_order_state_query_two_reset_order_coupled_with_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "query_two_reset_order_coupled_with_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_default_order_state_query_two_reset_order_coupled_with_shared_maintained_query_two_family_state_present": any(
            state.get(
                "query_two_reset_order_coupled_with_shared_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_default_order_state_query_two_reset_order_coupled_with_shared_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "query_two_reset_order_coupled_with_shared_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_default_order_state_query_two_reset_order_coupled_with_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "query_two_reset_order_coupled_with_shared_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
    }


def summarize_split_bundle_reset_order_default_order_query_two_correlation(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
    cache_reset_query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)
    if cache_reset_query_two_alignment is None:
        cache_reset_query_two_alignment = summarize_split_bundle_cache_reset_query_two_alignment(
            reports
        )

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }
    cache_reset_query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (cache_reset_query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        reset_order_state = split_bundle_direct_order_state(
            (((report.get("cache_reset") or {}).get("split") or {}).get("reset_order") or [])
        )
        reset_order_state_id = str(reset_order_state.get("state_id") or "missing")
        default_order_state = split_bundle_surface_state(report, "default_order")
        default_order_state_id = str(default_order_state.get("state_id") or "missing")
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        cache_reset_query_two_state = cache_reset_query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
            },
        )
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )
        maintained_query_two_family_identity = maintained_query_two_family_identity_state(
            maintained_query_two_family_state
        )

        if reset_order_state_id not in grouped_states:
            grouped_states[reset_order_state_id] = {
                "reset_order_state_id": reset_order_state_id,
                "reset_order_state_label": str(reset_order_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "default_order_states": [],
                "maintained_query_two_family_states": [],
                "maintained_query_two_family_identity_states": [],
            }
            ordered_state_ids.append(reset_order_state_id)

        state = grouped_states[reset_order_state_id]
        state["bundle_labels"].append(bundle_label)

        default_order_states = state["default_order_states"]
        existing_default_order_state = next(
            (
                item
                for item in default_order_states
                if str(item.get("state_id") or "missing") == default_order_state_id
            ),
            None,
        )
        if existing_default_order_state is None:
            existing_default_order_state = {
                "state_id": default_order_state_id,
                "state_label": str(default_order_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "query_two_states": [],
                "maintained_query_two_family_states": [],
            }
            default_order_states.append(existing_default_order_state)
        existing_default_order_state["bundle_labels"].append(bundle_label)

        query_two_states = existing_default_order_state["query_two_states"]
        existing_query_two_state = next(
            (
                item
                for item in query_two_states
                if str(item.get("state_id") or "missing") == query_two_state_id
            ),
            None,
        )
        if existing_query_two_state is None:
            existing_query_two_state = {
                "state_id": query_two_state_id,
                "state_label": str(query_two_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "cache_reset_query_two_states": [],
                "maintained_query_two_family_states": [],
            }
            query_two_states.append(existing_query_two_state)
        existing_query_two_state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            existing_query_two_state["cache_reset_query_two_states"],
            cache_reset_query_two_state,
            bundle_label,
        )

        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                existing_query_two_state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )
            append_bundle_state(
                existing_default_order_state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )
            append_bundle_state(
                state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )
            append_bundle_state(
                state["maintained_query_two_family_identity_states"],
                maintained_query_two_family_identity,
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        default_order_states = state.get("default_order_states") or []
        for default_order_state in default_order_states:
            query_two_states = default_order_state.get("query_two_states") or []
            default_order_state["query_two_fanout_present"] = len(query_two_states) > 1
            maintained_family_states = default_order_state.get("maintained_query_two_family_states") or []
            default_order_state["has_maintained_query_two_family_annotations"] = bool(
                maintained_family_states
            )
            default_order_state["all_bundles_same_maintained_query_two_family_state"] = (
                len(maintained_family_states) <= 1
            )
            default_order_state["maintained_query_two_family_fanout_present"] = (
                len(maintained_family_states) > 1
            )
            default_order_state["non_exact_maintained_query_two_family_state_present"] = any(
                not family_state.get("all_surfaces_exact", False)
                for family_state in maintained_family_states
            )
            for query_two_state in query_two_states:
                cache_reset_query_two_states = query_two_state.get("cache_reset_query_two_states") or []
                query_two_state["cache_reset_query_two_fanout_present"] = (
                    len(cache_reset_query_two_states) > 1
                )
                query_two_state["has_non_missing_cache_reset_query_two_state"] = any(
                    str(cache_reset_query_two_state.get("state_id") or "missing") != "missing"
                    for cache_reset_query_two_state in cache_reset_query_two_states
                )
                maintained_family_states = query_two_state.get("maintained_query_two_family_states") or []
                query_two_state["has_maintained_query_two_family_annotations"] = bool(
                    maintained_family_states
                )
                query_two_state["all_bundles_same_maintained_query_two_family_state"] = (
                    len(maintained_family_states) <= 1
                )
                query_two_state["maintained_query_two_family_fanout_present"] = (
                    len(maintained_family_states) > 1
                )
                query_two_state["non_exact_maintained_query_two_family_state_present"] = any(
                    not family_state.get("all_surfaces_exact", False)
                    for family_state in maintained_family_states
                )

        state["default_order_fanout_present"] = len(default_order_states) > 1
        unique_query_two_state_ids = {
            str(query_two_state.get("state_id") or "missing")
            for default_order_state in default_order_states
            for query_two_state in (default_order_state.get("query_two_states") or [])
        }
        unique_cache_reset_query_two_state_ids = {
            str(cache_reset_query_two_state.get("state_id") or "missing")
            for default_order_state in default_order_states
            for query_two_state in (default_order_state.get("query_two_states") or [])
            for cache_reset_query_two_state in (query_two_state.get("cache_reset_query_two_states") or [])
        }
        state["query_two_fanout_present"] = len(unique_query_two_state_ids) > 1
        state["cache_reset_query_two_fanout_present"] = (
            len(unique_cache_reset_query_two_state_ids) > 1
        )
        state["default_order_query_two_fanout_present"] = (
            state.get("default_order_fanout_present", False)
            and state.get("query_two_fanout_present", False)
        )
        state["default_order_query_two_reset_query_two_fanout_present"] = (
            state.get("default_order_query_two_fanout_present", False)
            and state.get("cache_reset_query_two_fanout_present", False)
        )
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
        maintained_family_identity_states = state.get("maintained_query_two_family_identity_states") or []
        state["has_maintained_query_two_family_identity_annotations"] = bool(
            maintained_family_identity_states
        )
        state["all_bundles_same_maintained_query_two_family_identity_state"] = (
            len(maintained_family_identity_states) <= 1
        )
        state["non_exact_maintained_query_two_family_identity_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_identity_states
        )
        state["default_order_query_two_maintained_query_two_family_fanout_present"] = (
            state.get("default_order_query_two_fanout_present", False)
            and state.get("maintained_query_two_family_fanout_present", False)
        )
        state["default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present"] = (
            state.get("default_order_query_two_fanout_present", False)
            and state.get("has_maintained_query_two_family_identity_annotations", False)
            and state.get("all_bundles_same_maintained_query_two_family_identity_state", False)
            and not state.get("non_exact_maintained_query_two_family_identity_state_present", False)
        )
        state["default_order_query_two_reset_query_two_maintained_query_two_family_fanout_present"] = (
            state.get("default_order_query_two_reset_query_two_fanout_present", False)
            and state.get("maintained_query_two_family_fanout_present", False)
        )
        state["default_order_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"] = (
            state.get("default_order_query_two_fanout_present", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
        )
        state[
            "default_order_query_two_reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
        ] = (
            state.get("default_order_query_two_reset_query_two_fanout_present", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
        )

    return {
        "states": states,
        "shared_reset_order_state_default_order_query_two_fanout_present": any(
            state.get("default_order_query_two_fanout_present", False) for state in states
        ),
        "shared_reset_order_state_default_order_query_two_reset_query_two_fanout_present": any(
            state.get("default_order_query_two_reset_query_two_fanout_present", False)
            for state in states
        ),
        "shared_reset_order_state_default_order_query_two_maintained_query_two_family_fanout_present": any(
            state.get("default_order_query_two_maintained_query_two_family_fanout_present", False)
            for state in states
        ),
        "shared_reset_order_state_default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_reset_order_state_default_order_query_two_reset_query_two_maintained_query_two_family_fanout_present": any(
            state.get(
                "default_order_query_two_reset_query_two_maintained_query_two_family_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_reset_order_state_default_order_query_two_fanout_with_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "default_order_query_two_fanout_with_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
        "shared_reset_order_state_default_order_query_two_reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "default_order_query_two_reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
    }


def summarize_split_bundle_replay_order_default_order_query_two_correlation(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        split = report.get("split") or {}
        replay_order_state = split_bundle_direct_order_state(split.get("replay_order") or [])
        replay_order_state_id = str(replay_order_state.get("state_id") or "missing")
        default_order_state = split_bundle_direct_order_state(split.get("order") or [])
        default_order_state_id = str(default_order_state.get("state_id") or "missing")
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )
        maintained_query_two_family_identity = maintained_query_two_family_identity_state(
            maintained_query_two_family_state
        )

        if replay_order_state_id not in grouped_states:
            grouped_states[replay_order_state_id] = {
                "replay_order_state_id": replay_order_state_id,
                "replay_order_state_label": str(replay_order_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "default_order_states": [],
                "maintained_query_two_family_states": [],
                "maintained_query_two_family_identity_states": [],
            }
            ordered_state_ids.append(replay_order_state_id)

        state = grouped_states[replay_order_state_id]
        state["bundle_labels"].append(bundle_label)

        default_order_states = state["default_order_states"]
        existing_default_order_state = next(
            (
                item
                for item in default_order_states
                if str(item.get("state_id") or "missing") == default_order_state_id
            ),
            None,
        )
        if existing_default_order_state is None:
            existing_default_order_state = {
                "state_id": default_order_state_id,
                "state_label": str(default_order_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "query_two_states": [],
            }
            default_order_states.append(existing_default_order_state)
        existing_default_order_state["bundle_labels"].append(bundle_label)

        query_two_states = existing_default_order_state["query_two_states"]
        existing_query_two_state = next(
            (
                item
                for item in query_two_states
                if str(item.get("state_id") or "missing") == query_two_state_id
            ),
            None,
        )
        if existing_query_two_state is None:
            existing_query_two_state = {
                "state_id": query_two_state_id,
                "state_label": str(query_two_state.get("state_label") or "missing"),
                "bundle_labels": [],
            }
            query_two_states.append(existing_query_two_state)
        existing_query_two_state["bundle_labels"].append(bundle_label)

        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )
            append_bundle_state(
                state["maintained_query_two_family_identity_states"],
                maintained_query_two_family_identity,
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        default_order_states = state.get("default_order_states") or []
        for default_order_state in default_order_states:
            default_order_state["query_two_fanout_present"] = (
                len(default_order_state.get("query_two_states") or []) > 1
            )

        state["default_order_fanout_present"] = len(default_order_states) > 1
        unique_query_two_state_ids = {
            str(query_two_state.get("state_id") or "missing")
            for default_order_state in default_order_states
            for query_two_state in (default_order_state.get("query_two_states") or [])
        }
        state["query_two_fanout_present"] = len(unique_query_two_state_ids) > 1
        state["default_order_query_two_fanout_present"] = (
            state.get("default_order_fanout_present", False)
            and state.get("query_two_fanout_present", False)
        )
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
        maintained_family_identity_states = state.get("maintained_query_two_family_identity_states") or []
        state["has_maintained_query_two_family_identity_annotations"] = bool(
            maintained_family_identity_states
        )
        state["all_bundles_same_maintained_query_two_family_identity_state"] = (
            len(maintained_family_identity_states) <= 1
        )
        state["non_exact_maintained_query_two_family_identity_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_identity_states
        )
        state["default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present"] = (
            state.get("default_order_query_two_fanout_present", False)
            and state.get("has_maintained_query_two_family_identity_annotations", False)
            and state.get("all_bundles_same_maintained_query_two_family_identity_state", False)
            and not state.get("non_exact_maintained_query_two_family_identity_state_present", False)
        )

    return {
        "states": states,
        "shared_replay_order_state_default_order_query_two_fanout_present": any(
            state.get("default_order_query_two_fanout_present", False) for state in states
        ),
        "shared_replay_order_state_default_order_query_two_fanout_with_shared_maintained_query_two_family_state_present": any(
            state.get("default_order_query_two_fanout_present", False)
            and state.get("has_maintained_query_two_family_identity_annotations", False)
            and state.get("all_bundles_same_maintained_query_two_family_identity_state", False)
            for state in states
        ),
        "shared_replay_order_state_default_order_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present": any(
            state.get("default_order_query_two_fanout_present", False)
            and state.get("has_maintained_query_two_family_identity_annotations", False)
            and state.get("all_bundles_same_maintained_query_two_family_identity_state", False)
            and state.get("non_exact_maintained_query_two_family_identity_state_present", False)
            for state in states
        ),
        "shared_replay_order_state_default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
    }


def summarize_split_bundle_runtime_env_query_two_correlation(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_labels: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        command_context = report.get("split_qmd_command_context") or {}
        runtime_focus = (command_context.get("semantic_focus_paths") or {}).get("runtime_env") or {}
        runtime_state_label = ", ".join(
            f"{key}={runtime_focus[key]}"
            for key in sorted(runtime_focus)
            if runtime_focus.get(key) not in (None, "")
        ) or "<none>"
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")

        if runtime_state_label not in grouped_states:
            grouped_states[runtime_state_label] = {
                "runtime_env_state_label": runtime_state_label,
                "bundle_labels": [],
                "query_two_states": [],
                "all_bundles_same_query_two_state": True,
            }
            ordered_state_labels.append(runtime_state_label)

        state = grouped_states[runtime_state_label]
        state["bundle_labels"].append(bundle_label)

        query_two_states = state["query_two_states"]
        existing_query_two_state = next(
            (
                item
                for item in query_two_states
                if str(item.get("state_id") or "missing") == query_two_state_id
            ),
            None,
        )
        if existing_query_two_state is None:
            existing_query_two_state = {
                "state_id": query_two_state_id,
                "state_label": str(query_two_state.get("state_label") or "missing"),
                "bundle_labels": [],
            }
            query_two_states.append(existing_query_two_state)
        existing_query_two_state["bundle_labels"].append(bundle_label)

    states = [grouped_states[state_label] for state_label in ordered_state_labels]
    for state in states:
        state["all_bundles_same_query_two_state"] = len(state.get("query_two_states") or []) == 1

    return {
        "states": states,
        "shared_runtime_env_state_fanout_present": any(
            not state.get("all_bundles_same_query_two_state", False) for state in states
        ),
    }


def summarize_split_bundle_runtime_env_default_order_query_two_correlation(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        runtime_env_state = split_bundle_runtime_env_state(report)
        runtime_env_state_id = str(runtime_env_state.get("state_id") or "missing")
        default_order_state = split_bundle_surface_state(report, "default_order")
        default_order_state_id = str(default_order_state.get("state_id") or "missing")
        smart_query_alignment_state = split_bundle_surface_state(report, "smart_query_default_alignment")
        query_document_source_state = split_bundle_surface_state(report, "query_document_source")
        reset_order_state = split_bundle_direct_order_state(
            (((report.get("cache_reset") or {}).get("split") or {}).get("reset_order") or [])
        )
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )

        if runtime_env_state_id not in grouped_states:
            grouped_states[runtime_env_state_id] = {
                "runtime_env_state_id": runtime_env_state_id,
                "runtime_env_state_label": str(runtime_env_state.get("state_label") or "<none>"),
                "bundle_labels": [],
                "default_order_states": [],
                "query_document_source_states": [],
                "maintained_query_two_family_identity_states": [],
            }
            ordered_state_ids.append(runtime_env_state_id)

        state = grouped_states[runtime_env_state_id]
        state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            state["query_document_source_states"],
            query_document_source_state,
            bundle_label,
        )

        default_order_states = state["default_order_states"]
        existing_default_order_state = next(
            (
                item
                for item in default_order_states
                if str(item.get("state_id") or "missing") == default_order_state_id
            ),
            None,
        )
        if existing_default_order_state is None:
            existing_default_order_state = {
                "state_id": default_order_state_id,
                "state_label": str(default_order_state.get("state_label") or "missing"),
                "kind": str(default_order_state.get("kind") or "missing"),
                "bundle_labels": [],
                "smart_query_alignment_states": [],
                "query_two_states": [],
                "maintained_query_two_family_states": [],
            }
            default_order_states.append(existing_default_order_state)
        existing_default_order_state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            existing_default_order_state["smart_query_alignment_states"],
            smart_query_alignment_state,
            bundle_label,
        )

        query_two_states = existing_default_order_state["query_two_states"]
        existing_query_two_state = next(
            (
                item
                for item in query_two_states
                if str(item.get("state_id") or "missing") == query_two_state_id
            ),
            None,
        )
        if existing_query_two_state is None:
            existing_query_two_state = {
                "state_id": query_two_state_id,
                "state_label": str(query_two_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "reset_order_states": [],
            }
            query_two_states.append(existing_query_two_state)
        existing_query_two_state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            existing_query_two_state["reset_order_states"],
            reset_order_state,
            bundle_label,
        )

        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                existing_default_order_state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )
            append_bundle_state(
                state["maintained_query_two_family_identity_states"],
                maintained_query_two_family_identity_state(maintained_query_two_family_state),
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        default_order_states = state.get("default_order_states") or []
        for default_order_state in default_order_states:
            smart_query_alignment_states = default_order_state.get("smart_query_alignment_states") or []
            query_two_states = default_order_state.get("query_two_states") or []
            maintained_family_states = default_order_state.get("maintained_query_two_family_states") or []
            for query_two_state in query_two_states:
                reset_order_states = query_two_state.get("reset_order_states") or []
                query_two_state["has_non_missing_reset_order_state"] = any(
                    str(reset_order_state.get("kind") or "") != "missing"
                    for reset_order_state in reset_order_states
                )
                query_two_state["all_bundles_same_reset_order_state"] = (
                    len(reset_order_states) <= 1
                )
            default_order_state["has_smart_query_alignment_annotations"] = bool(
                smart_query_alignment_states
            )
            default_order_state["all_bundles_same_smart_query_alignment_state"] = (
                len(smart_query_alignment_states) <= 1
            )
            default_order_state["exact_smart_query_alignment_state_present"] = any(
                str(smart_query_alignment_state.get("kind") or "") == "local-exact"
                for smart_query_alignment_state in smart_query_alignment_states
            )
            default_order_state["exact_maintained_default_order_state_present"] = (
                str(default_order_state.get("kind") or "") == "exact"
            )
            default_order_state[
                "exact_smart_query_alignment_without_exact_maintained_default_order_state_present"
            ] = (
                default_order_state.get("exact_smart_query_alignment_state_present", False)
                and not default_order_state.get("exact_maintained_default_order_state_present", False)
            )
            default_order_state["has_maintained_query_two_family_annotations"] = bool(
                maintained_family_states
            )
            default_order_state["all_bundles_same_maintained_query_two_family_state"] = (
                len(maintained_family_states) <= 1
            )
            default_order_state["maintained_query_two_family_fanout_present"] = (
                len(maintained_family_states) > 1
            )
            default_order_state["non_exact_maintained_query_two_family_state_present"] = any(
                not family_state.get("all_surfaces_exact", False)
                for family_state in maintained_family_states
            )
            default_order_state[
                "shared_maintained_query_two_family_across_query_two_fanout_present"
            ] = (
                len(query_two_states) > 1
                and default_order_state.get(
                    "has_maintained_query_two_family_annotations", False
                )
                and default_order_state.get(
                    "all_bundles_same_maintained_query_two_family_state", False
                )
            )
            default_order_state[
                "shared_non_exact_maintained_query_two_family_across_query_two_fanout_present"
            ] = (
                default_order_state.get(
                    "shared_maintained_query_two_family_across_query_two_fanout_present",
                    False,
                )
                and default_order_state.get(
                    "non_exact_maintained_query_two_family_state_present", False
                )
            )
            default_order_state[
                "shared_exact_maintained_query_two_family_across_query_two_fanout_present"
            ] = (
                default_order_state.get(
                    "shared_maintained_query_two_family_across_query_two_fanout_present",
                    False,
                )
                and not default_order_state.get(
                    "shared_non_exact_maintained_query_two_family_across_query_two_fanout_present",
                    False,
                )
            )
            unique_reset_order_state_ids = {
                str(reset_order_state.get("state_id") or "missing")
                for query_two_state in query_two_states
                for reset_order_state in (query_two_state.get("reset_order_states") or [])
            }
            default_order_state["has_non_missing_reset_order_state"] = any(
                query_two_state.get("has_non_missing_reset_order_state", False)
                for query_two_state in query_two_states
            )
            default_order_state["query_two_reset_order_fanout_present"] = (
                len(unique_reset_order_state_ids) > 1
            )
            default_order_state["all_query_two_states_single_reset_order"] = all(
                len(query_two_state.get("reset_order_states") or []) <= 1
                for query_two_state in query_two_states
            )
            unique_query_two_reset_order_state_ids = {
                str((query_two_state.get("reset_order_states") or [{}])[0].get("state_id") or "missing")
                for query_two_state in query_two_states
                if len(query_two_state.get("reset_order_states") or []) == 1
            }
            default_order_state["distinct_reset_order_per_query_two_state"] = (
                default_order_state.get("all_query_two_states_single_reset_order", False)
                and len(unique_query_two_reset_order_state_ids) == len(query_two_states)
            )
            default_order_state["query_two_reset_order_coupled"] = (
                len(query_two_states) > 1
                and default_order_state.get("query_two_reset_order_fanout_present", False)
                and default_order_state.get("distinct_reset_order_per_query_two_state", False)
            )
            default_order_state["stable_reset_order_across_query_two_fanout_present"] = (
                len(query_two_states) > 1
                and default_order_state.get("has_non_missing_reset_order_state", False)
                and len(unique_reset_order_state_ids) == 1
            )
        unique_query_two_state_ids = {
            str(query_two_state.get("state_id") or "missing")
            for default_order_state in default_order_states
            for query_two_state in (default_order_state.get("query_two_states") or [])
        }
        maintained_family_states = [
            family_state
            for default_order_state in default_order_states
            for family_state in (default_order_state.get("maintained_query_two_family_states") or [])
        ]
        query_document_source_states = state.get("query_document_source_states") or []
        state["has_non_missing_query_document_source_state"] = any(
            str(query_document_source_state.get("kind") or "") != "missing"
            for query_document_source_state in query_document_source_states
        )
        state["all_bundles_same_query_document_source_state"] = (
            len(query_document_source_states) <= 1
        )
        state["all_bundles_same_default_order_state"] = len(default_order_states) <= 1
        state["all_bundles_same_query_two_state"] = len(unique_query_two_state_ids) <= 1
        state["default_order_fanout_present"] = len(default_order_states) > 1
        state["query_two_fanout_present"] = len(unique_query_two_state_ids) > 1
        state["default_order_query_two_fanout_present"] = (
            state.get("default_order_fanout_present", False)
            and state.get("query_two_fanout_present", False)
        )
        state["shared_query_document_source_across_default_order_query_two_fanout_present"] = (
            state.get("default_order_query_two_fanout_present", False)
            and state.get("has_non_missing_query_document_source_state", False)
            and state.get("all_bundles_same_query_document_source_state", False)
        )
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
        maintained_family_identity_states = state.get("maintained_query_two_family_identity_states") or []
        state["has_maintained_query_two_family_identity_annotations"] = bool(
            maintained_family_identity_states
        )
        state["all_bundles_same_maintained_query_two_family_identity_state"] = (
            len(maintained_family_identity_states) <= 1
        )
        state["non_exact_maintained_query_two_family_identity_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_identity_states
        )
        state["shared_maintained_query_two_family_across_default_order_query_two_fanout_present"] = (
            state.get("default_order_query_two_fanout_present", False)
            and state.get("has_maintained_query_two_family_identity_annotations", False)
            and state.get("all_bundles_same_maintained_query_two_family_identity_state", False)
        )
        state[
            "shared_non_exact_maintained_query_two_family_across_default_order_query_two_fanout_present"
        ] = (
            state.get(
                "shared_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            and state.get("non_exact_maintained_query_two_family_identity_state_present", False)
        )
        state[
            "shared_exact_maintained_query_two_family_across_default_order_query_two_fanout_present"
        ] = (
            state.get(
                "shared_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            and not state.get(
                "shared_non_exact_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
        )
        state[
            "shared_query_document_source_and_shared_maintained_query_two_family_across_default_order_query_two_fanout_present"
        ] = (
            state.get("shared_query_document_source_across_default_order_query_two_fanout_present", False)
            and state.get(
                "shared_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
        )
        state[
            "shared_query_document_source_and_shared_non_exact_maintained_query_two_family_across_default_order_query_two_fanout_present"
        ] = (
            state.get(
                "shared_query_document_source_and_shared_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            and state.get(
                "shared_non_exact_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
        )
        state[
            "shared_query_document_source_and_shared_exact_maintained_query_two_family_across_default_order_query_two_fanout_present"
        ] = (
            state.get(
                "shared_query_document_source_and_shared_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            and state.get(
                "shared_exact_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
        )
        state["default_order_query_two_reset_order_fanout_present"] = any(
            default_order_state.get("query_two_reset_order_fanout_present", False)
            for default_order_state in default_order_states
        )
        state["default_order_query_two_reset_order_coupled_present"] = any(
            default_order_state.get("query_two_reset_order_coupled", False)
            for default_order_state in default_order_states
        )
        state["default_order_query_two_stable_reset_order_present"] = any(
            default_order_state.get("stable_reset_order_across_query_two_fanout_present", False)
            for default_order_state in default_order_states
        )

    return {
        "states": states,
        "shared_runtime_env_state_default_order_query_two_fanout_present": any(
            state.get("default_order_query_two_fanout_present", False) for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_maintained_query_two_family_fanout_present": any(
            state.get("maintained_query_two_family_fanout_present", False) for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_fanout_with_non_exact_maintained_query_two_family_state_present": any(
            state.get("default_order_query_two_fanout_present", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_maintained_query_two_family_state_present": any(
            state.get(
                "shared_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "shared_non_exact_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "shared_exact_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_query_document_source_state_present": any(
            state.get("shared_query_document_source_across_default_order_query_two_fanout_present", False)
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_query_document_source_and_shared_maintained_query_two_family_state_present": any(
            state.get(
                "shared_query_document_source_and_shared_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_query_document_source_and_shared_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "shared_query_document_source_and_shared_non_exact_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_query_document_source_and_shared_exact_maintained_query_two_family_state_present": any(
            state.get(
                "shared_query_document_source_and_shared_exact_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_reset_order_fanout_present": any(
            state.get("default_order_query_two_reset_order_fanout_present", False)
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_reset_order_coupled_present": any(
            state.get("default_order_query_two_reset_order_coupled_present", False)
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_present": any(
            state.get("default_order_query_two_stable_reset_order_present", False)
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_query_document_source_state_present": any(
            state.get("default_order_query_two_stable_reset_order_present", False)
            and state.get("shared_query_document_source_across_default_order_query_two_fanout_present", False)
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_maintained_query_two_family_state_present": any(
            state.get("default_order_query_two_stable_reset_order_present", False)
            and state.get(
                "shared_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present": any(
            state.get("default_order_query_two_stable_reset_order_present", False)
            and state.get(
                "shared_non_exact_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            for state in states
        ),
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present": any(
            state.get("default_order_query_two_stable_reset_order_present", False)
            and state.get(
                "shared_exact_maintained_query_two_family_across_default_order_query_two_fanout_present",
                False,
            )
            for state in states
        ),
    }


def split_bundle_runtime_env_state(report: dict[str, Any]) -> dict[str, str]:
    command_context = report.get("split_qmd_command_context") or {}
    runtime_focus = (command_context.get("semantic_focus_paths") or {}).get("runtime_env") or {}
    runtime_items = [
        (str(key), str(runtime_focus[key]))
        for key in sorted(runtime_focus)
        if runtime_focus.get(key) not in (None, "")
    ]
    if not runtime_items:
        return {
            "state_id": "missing",
            "state_label": "<none>",
        }

    runtime_state_label = ", ".join(f"{key}={value}" for key, value in runtime_items)
    return {
        "state_id": "runtime-env:" + "\x1f".join(
            f"{key}={value}" for key, value in runtime_items
        ),
        "state_label": runtime_state_label,
    }


def split_bundle_direct_order_state(order: list[str] | None) -> dict[str, str]:
    normalized_order = [str(value) for value in (order or []) if str(value)]
    if not normalized_order:
        return {
            "state_id": "missing",
            "state_label": "<none>",
        }

    return {
        "state_id": "sequence:" + "\x1f".join(normalized_order),
        "state_label": ", ".join(normalized_order),
    }


def split_bundle_query_count_state(query_count: Any) -> dict[str, str]:
    if query_count in (None, ""):
        return {
            "state_id": "missing",
            "state_label": "<none>",
        }

    return {
        "state_id": f"count:{query_count}",
        "state_label": str(query_count),
    }


def split_bundle_query_tail_state(sequence: list[str] | None, *, start_index: int = 2) -> dict[str, str]:
    normalized_sequence = [str(value) for value in (sequence or []) if str(value)]
    tail = normalized_sequence[start_index:]
    if not tail:
        return {
            "state_id": "missing",
            "state_label": "<none>",
        }

    return {
        "state_id": "sequence:" + "\x1f".join(tail),
        "state_label": " | ".join(tail),
    }


def split_bundle_query_first_later_query_state(
    sequence: list[str] | None,
    *,
    start_index: int = 2,
) -> dict[str, str]:
    normalized_sequence = [str(value) for value in (sequence or []) if str(value)]
    tail = normalized_sequence[start_index:]
    if not tail:
        return {
            "state_id": "missing",
            "state_label": "<none>",
        }

    first_later_query = tail[0]
    return {
        "state_id": f"query:{first_later_query}",
        "state_label": first_later_query,
    }


def split_bundle_later_query_state(split: dict[str, Any]) -> dict[str, Any]:
    query_count_state = split_bundle_query_count_state(split.get("query_count"))
    request_tail_state = split_bundle_query_tail_state(query_document_signature_from_run(split))
    revealed_tail_state = split_bundle_query_tail_state(revealed_typed_query_from_run(split))
    typed_plan_tail_state = split_bundle_query_tail_state(typed_plan_signature_from_run(split))
    request_first_later_query_state = split_bundle_query_first_later_query_state(
        query_document_signature_from_run(split)
    )
    revealed_first_later_query_state = split_bundle_query_first_later_query_state(
        revealed_typed_query_from_run(split)
    )
    typed_plan_first_later_query_state = split_bundle_query_first_later_query_state(
        typed_plan_signature_from_run(split)
    )

    return {
        "state_id": "|".join(
            [
                f"query-count={query_count_state.get('state_id') or 'missing'}",
                f"request-tail={request_tail_state.get('state_id') or 'missing'}",
                f"revealed-tail={revealed_tail_state.get('state_id') or 'missing'}",
                f"typed-plan-tail={typed_plan_tail_state.get('state_id') or 'missing'}",
            ]
        ),
        "state_label": " | ".join(
            [
                f"query-count: {query_count_state.get('state_label') or '<none>'}",
                f"request-tail: {request_tail_state.get('state_label') or '<none>'}",
                f"revealed-tail: {revealed_tail_state.get('state_label') or '<none>'}",
                f"typed-plan-tail: {typed_plan_tail_state.get('state_label') or '<none>'}",
            ]
        ),
        "query_count_state": query_count_state,
        "request_tail_state": request_tail_state,
        "revealed_tail_state": revealed_tail_state,
        "typed_plan_tail_state": typed_plan_tail_state,
        "request_first_later_query_state": request_first_later_query_state,
        "revealed_first_later_query_state": revealed_first_later_query_state,
        "typed_plan_first_later_query_state": typed_plan_first_later_query_state,
    }


def append_bundle_state(
    grouped_states: list[dict[str, Any]],
    state: dict[str, str],
    bundle_label: str,
) -> None:
    state_id = str(state.get("state_id") or "missing")
    existing_state = next(
        (
            item
            for item in grouped_states
            if str(item.get("state_id") or "missing") == state_id
        ),
        None,
    )
    if existing_state is None:
        existing_state = {
            **{key: value for key, value in state.items() if key != "bundle_labels"},
            "state_id": state_id,
            "state_label": str(state.get("state_label") or "<none>"),
            "bundle_labels": [],
        }
        grouped_states.append(existing_state)
    existing_state["bundle_labels"].append(bundle_label)


def summarize_best_or_exact_maintained_family_state(
    report: dict[str, Any],
    *,
    exact_family_key: str,
    best_match_key: str,
    maintained_family_key: str,
) -> dict[str, Any]:
    family_summary = report.get("family_summary") or {}
    maintained_family_summary = report.get("maintained_family_summary") or {}
    best_matches = report.get("best_matches") or {}
    surface_family_summary = maintained_family_summary.get(maintained_family_key) or {}

    exact_family_id = family_summary.get(exact_family_key)
    if exact_family_id:
        family_record = family_record_for_id(surface_family_summary, str(exact_family_id)) or {}
        family_run_labels = sorted(
            str(value)
            for value in (family_record.get("run_labels") or [])
            if value is not None
        )
        value_preview = family_record.get("value_preview")
        state_label = f"exact {exact_family_id}"
        if family_run_labels:
            state_label += f" [{', '.join(family_run_labels)}]"
        if value_preview:
            state_label += f" :: {value_preview}"
        return {
            "state_id": f"exact:{exact_family_id}:{value_preview or '<none>'}",
            "state_label": state_label,
            "kind": "exact",
            "family_id": str(exact_family_id),
            "family_run_labels": family_run_labels,
            "value_preview": value_preview,
        }

    best_match = best_matches.get(best_match_key) or {}
    run_label = str(best_match.get("run_label") or "").strip()
    if not run_label:
        return missing_surface_state()

    family_record = family_record_for_run(surface_family_summary, run_label)
    if not family_record:
        return missing_surface_state()

    family_id = str(family_record.get("family_id") or "<none>")
    family_run_labels = sorted(
        str(value)
        for value in (family_record.get("run_labels") or [])
        if value is not None
    ) or [run_label]
    first_divergence = str(best_match.get("first_divergence") or "<none>")
    value_preview = family_record.get("value_preview")
    state_label = f"best {family_id} [{', '.join(family_run_labels)}] ({first_divergence})"
    if value_preview:
        state_label += f" :: {value_preview}"
    return {
        "state_id": f"best:{family_id}:{first_divergence}:{value_preview or '<none>'}",
        "state_label": state_label,
        "kind": "best",
        "run_label": run_label,
        "family_id": family_id,
        "family_run_labels": family_run_labels,
        "first_divergence": first_divergence,
        "value_preview": value_preview,
    }


def summarize_split_bundle_query_two_maintained_family_state(report: dict[str, Any]) -> dict[str, Any]:
    request_state = summarize_best_or_exact_maintained_family_state(
        report,
        exact_family_key="split_query_document_second_query_exact_family_id",
        best_match_key="query_document_second_query",
        maintained_family_key="query_document_second_query",
    )
    revealed_state = summarize_best_or_exact_maintained_family_state(
        report,
        exact_family_key="split_revealed_second_typed_query_exact_family_id",
        best_match_key="revealed_second_typed_query",
        maintained_family_key="revealed_second_typed_query",
    )
    typed_plan_state = summarize_best_or_exact_maintained_family_state(
        report,
        exact_family_key="split_typed_plan_second_non_hyde_query_exact_family_id",
        best_match_key="typed_plan_second_non_hyde_query",
        maintained_family_key="typed_plan_second_non_hyde_query",
    )

    surface_states = [request_state, revealed_state, typed_plan_state]
    non_missing_surface_states = [
        state for state in surface_states if str(state.get("kind") or "missing") != "missing"
    ]
    all_surfaces_exact = bool(non_missing_surface_states) and all(
        str(state.get("kind") or "missing") == "exact" for state in non_missing_surface_states
    )

    return {
        "state_id": " | ".join(
            [
                f"request={request_state.get('state_id') or 'missing'}",
                f"revealed={revealed_state.get('state_id') or 'missing'}",
                f"typed-plan={typed_plan_state.get('state_id') or 'missing'}",
            ]
        ),
        "state_label": "; ".join(
            [
                f"request={request_state.get('state_label') or 'missing'}",
                f"revealed={revealed_state.get('state_label') or 'missing'}",
                f"typed-plan={typed_plan_state.get('state_label') or 'missing'}",
            ]
        ),
        "kind": "exact" if all_surfaces_exact else "non-exact" if non_missing_surface_states else "missing",
        "request_state": request_state,
        "revealed_state": revealed_state,
        "typed_plan_state": typed_plan_state,
        "has_any_surface": bool(non_missing_surface_states),
        "all_surfaces_exact": all_surfaces_exact,
    }


def maintained_query_two_family_identity_state(family_state: dict[str, Any]) -> dict[str, Any]:
    if not family_state.get("has_any_surface"):
        return missing_surface_state()

    surface_entries: list[tuple[str, dict[str, Any]]] = [
        ("request", family_state.get("request_state") or missing_surface_state()),
        ("revealed", family_state.get("revealed_state") or missing_surface_state()),
        ("typed-plan", family_state.get("typed_plan_state") or missing_surface_state()),
    ]
    non_missing_surface_entries = [
        (surface_name, surface_state)
        for surface_name, surface_state in surface_entries
        if str(surface_state.get("kind") or "missing") != "missing"
    ]
    if not non_missing_surface_entries:
        return missing_surface_state()

    all_surfaces_exact = all(
        str(surface_state.get("kind") or "missing") == "exact"
        for _, surface_state in non_missing_surface_entries
    )

    state_id_parts: list[str] = []
    state_label_parts: list[str] = []
    for surface_name, surface_state in surface_entries:
        kind = str(surface_state.get("kind") or "missing")
        if kind == "missing":
            state_id_parts.append(f"{surface_name}=missing")
            state_label_parts.append(f"{surface_name}=missing")
            continue

        family_id = str(surface_state.get("family_id") or "<none>")
        family_run_labels = ", ".join(surface_state.get("family_run_labels") or [])
        value_preview = surface_state.get("value_preview")
        state_id_parts.append(
            "::".join(
                [
                    surface_name,
                    kind,
                    family_id,
                    ",".join(surface_state.get("family_run_labels") or []),
                    str(value_preview or "<none>"),
                ]
            )
        )
        state_label = f"{surface_name}={kind} {family_id}"
        if family_run_labels:
            state_label += f" [{family_run_labels}]"
        if value_preview:
            state_label += f" :: {value_preview}"
        state_label_parts.append(state_label)

    return {
        "state_id": " | ".join(state_id_parts),
        "state_label": "; ".join(state_label_parts),
        "kind": "exact" if all_surfaces_exact else "non-exact",
        "has_any_surface": True,
        "all_surfaces_exact": all_surfaces_exact,
    }


def order_fanout_surfaces(state: dict[str, Any]) -> list[str]:
    surfaces: list[str] = []
    if state.get("default_order_fanout_present"):
        surfaces.append("default")
    if state.get("replay_order_fanout_present"):
        surfaces.append("replay")
    if state.get("reset_order_fanout_present"):
        surfaces.append("cache-reset")
    return surfaces


def render_order_fanout_scope_label(surfaces: list[str]) -> str:
    if not surfaces:
        return "none"
    if len(surfaces) == 1:
        return f"{surfaces[0]} only"
    return " + ".join(surfaces)


def later_query_fanout_surfaces(state: dict[str, Any]) -> list[str]:
    surfaces: list[str] = []
    if state.get("query_count_fanout_present"):
        surfaces.append("query-count")
    if state.get("request_tail_fanout_present"):
        surfaces.append("request-tail")
    if state.get("revealed_tail_fanout_present"):
        surfaces.append("revealed-tail")
    if state.get("typed_plan_tail_fanout_present"):
        surfaces.append("typed-plan-tail")
    return surfaces


def render_later_query_fanout_scope_label(surfaces: list[str]) -> str:
    if not surfaces:
        return "none"
    if len(surfaces) == 1:
        return f"{surfaces[0]} only"
    return " + ".join(surfaces)


def later_query_branch_fanout_surfaces(state: dict[str, Any]) -> list[str]:
    surfaces: list[str] = []
    if state.get("request_first_later_query_fanout_present"):
        surfaces.append("request")
    if state.get("revealed_first_later_query_fanout_present"):
        surfaces.append("revealed")
    if state.get("typed_plan_first_later_query_fanout_present"):
        surfaces.append("typed-plan")
    return surfaces


def summarize_split_bundle_query_two_order_family_fanout(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )

        if query_two_state_id not in grouped_states:
            grouped_states[query_two_state_id] = {
                "query_two_state_id": query_two_state_id,
                "query_two_state_label": str(query_two_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "default_order_states": [],
                "replay_order_states": [],
                "reset_order_states": [],
                "maintained_query_two_family_states": [],
            }
            ordered_state_ids.append(query_two_state_id)

        state = grouped_states[query_two_state_id]
        state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            state["default_order_states"],
            split_bundle_direct_order_state((report.get("split") or {}).get("order") or []),
            bundle_label,
        )
        append_bundle_state(
            state["replay_order_states"],
            split_bundle_direct_order_state((report.get("split") or {}).get("replay_order") or []),
            bundle_label,
        )
        append_bundle_state(
            state["reset_order_states"],
            split_bundle_direct_order_state(((report.get("cache_reset") or {}).get("split") or {}).get("reset_order") or []),
            bundle_label,
        )
        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        state["default_order_fanout_present"] = len(state.get("default_order_states") or []) > 1
        state["replay_order_fanout_present"] = len(state.get("replay_order_states") or []) > 1
        state["reset_order_fanout_present"] = len(state.get("reset_order_states") or []) > 1
        state["multi_order_fanout_present"] = any(
            state.get(key, False)
            for key in [
                "default_order_fanout_present",
                "replay_order_fanout_present",
                "reset_order_fanout_present",
            ]
        )
        state["order_fanout_surfaces"] = order_fanout_surfaces(state)
        state["order_fanout_scope_label"] = render_order_fanout_scope_label(state["order_fanout_surfaces"])
        state["reset_only_order_fanout_present"] = state["order_fanout_surfaces"] == ["cache-reset"]
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
        state["multi_order_fanout_with_non_exact_maintained_query_two_family_state_present"] = (
            state.get("multi_order_fanout_present", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
        )

    return {
        "states": states,
        "shared_query_two_state_multi_order_fanout_present": any(
            state.get("multi_order_fanout_present", False) for state in states
        ),
        "shared_query_two_state_reset_only_order_fanout_present": any(
            state.get("reset_only_order_fanout_present", False) for state in states
        ),
        "shared_query_two_state_multi_order_fanout_with_non_exact_maintained_query_two_family_state_present": any(
            state.get("multi_order_fanout_with_non_exact_maintained_query_two_family_state_present", False)
            for state in states
        ),
    }


def summarize_split_bundle_query_two_later_query_fanout(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        split = report.get("split") or {}
        later_query_state = split_bundle_later_query_state(split)

        if query_two_state_id not in grouped_states:
            grouped_states[query_two_state_id] = {
                "query_two_state_id": query_two_state_id,
                "query_two_state_label": str(query_two_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "later_query_states": [],
                "query_count_states": [],
                "request_first_later_query_states": [],
                "revealed_first_later_query_states": [],
                "typed_plan_first_later_query_states": [],
                "request_tail_states": [],
                "revealed_tail_states": [],
                "typed_plan_tail_states": [],
            }
            ordered_state_ids.append(query_two_state_id)

        state = grouped_states[query_two_state_id]
        state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            state["later_query_states"],
            later_query_state,
            bundle_label,
        )
        append_bundle_state(
            state["query_count_states"],
            later_query_state.get("query_count_state") or split_bundle_query_count_state(split.get("query_count")),
            bundle_label,
        )
        append_bundle_state(
            state["request_first_later_query_states"],
            later_query_state.get("request_first_later_query_state")
            or split_bundle_query_first_later_query_state(query_document_signature_from_run(split)),
            bundle_label,
        )
        append_bundle_state(
            state["revealed_first_later_query_states"],
            later_query_state.get("revealed_first_later_query_state")
            or split_bundle_query_first_later_query_state(revealed_typed_query_from_run(split)),
            bundle_label,
        )
        append_bundle_state(
            state["typed_plan_first_later_query_states"],
            later_query_state.get("typed_plan_first_later_query_state")
            or split_bundle_query_first_later_query_state(typed_plan_signature_from_run(split)),
            bundle_label,
        )
        append_bundle_state(
            state["request_tail_states"],
            later_query_state.get("request_tail_state") or split_bundle_query_tail_state(query_document_signature_from_run(split)),
            bundle_label,
        )
        append_bundle_state(
            state["revealed_tail_states"],
            later_query_state.get("revealed_tail_state") or split_bundle_query_tail_state(revealed_typed_query_from_run(split)),
            bundle_label,
        )
        append_bundle_state(
            state["typed_plan_tail_states"],
            later_query_state.get("typed_plan_tail_state") or split_bundle_query_tail_state(typed_plan_signature_from_run(split)),
            bundle_label,
        )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        state["query_count_fanout_present"] = len(state.get("query_count_states") or []) > 1
        state["request_first_later_query_fanout_present"] = len(state.get("request_first_later_query_states") or []) > 1
        state["revealed_first_later_query_fanout_present"] = len(state.get("revealed_first_later_query_states") or []) > 1
        state["typed_plan_first_later_query_fanout_present"] = len(state.get("typed_plan_first_later_query_states") or []) > 1
        state["request_tail_fanout_present"] = len(state.get("request_tail_states") or []) > 1
        state["revealed_tail_fanout_present"] = len(state.get("revealed_tail_states") or []) > 1
        state["typed_plan_tail_fanout_present"] = len(state.get("typed_plan_tail_states") or []) > 1
        state["later_query_branch_fanout_present"] = any(
            state.get(key, False)
            for key in [
                "request_first_later_query_fanout_present",
                "revealed_first_later_query_fanout_present",
                "typed_plan_first_later_query_fanout_present",
            ]
        )
        state["later_query_branch_fanout_surfaces"] = later_query_branch_fanout_surfaces(state)
        state["later_query_branch_fanout_scope_label"] = render_later_query_fanout_scope_label(
            state["later_query_branch_fanout_surfaces"]
        )
        state["later_query_fanout_present"] = any(
            state.get(key, False)
            for key in [
                "query_count_fanout_present",
                "request_tail_fanout_present",
                "revealed_tail_fanout_present",
                "typed_plan_tail_fanout_present",
            ]
        )
        state["later_query_fanout_surfaces"] = later_query_fanout_surfaces(state)
        state["later_query_fanout_scope_label"] = render_later_query_fanout_scope_label(
            state["later_query_fanout_surfaces"]
        )
        state["deeper_later_query_fanout_present"] = (
            state.get("later_query_fanout_present", False)
            and not state.get("later_query_branch_fanout_present", False)
        )
        state["tail_only_later_query_fanout_present"] = (
            not state.get("query_count_fanout_present", False)
            and any(
                state.get(key, False)
                for key in [
                    "request_tail_fanout_present",
                    "revealed_tail_fanout_present",
                    "typed_plan_tail_fanout_present",
                ]
            )
        )

    return {
        "states": states,
        "shared_query_two_state_later_query_branch_fanout_present": any(
            state.get("later_query_branch_fanout_present", False) for state in states
        ),
        "shared_query_two_state_later_query_fanout_present": any(
            state.get("later_query_fanout_present", False) for state in states
        ),
        "shared_query_two_state_deeper_later_query_fanout_present": any(
            state.get("deeper_later_query_fanout_present", False) for state in states
        ),
        "shared_query_two_state_tail_only_later_query_fanout_present": any(
            state.get("tail_only_later_query_fanout_present", False) for state in states
        ),
    }


def summarize_split_bundle_query_two_later_query_order_family_fanout(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )
        split = report.get("split") or {}
        later_query_state = split_bundle_later_query_state(split)
        later_query_state_id = str(later_query_state.get("state_id") or "missing")
        combined_state_id = f"{query_two_state_id}\x1e{later_query_state_id}"

        if combined_state_id not in grouped_states:
            grouped_states[combined_state_id] = {
                "combined_state_id": combined_state_id,
                "query_two_state_id": query_two_state_id,
                "query_two_state_label": str(query_two_state.get("state_label") or "missing"),
                "later_query_state_id": later_query_state_id,
                "later_query_state_label": str(later_query_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "default_order_states": [],
                "replay_order_states": [],
                "reset_order_states": [],
                "maintained_query_two_family_states": [],
            }
            ordered_state_ids.append(combined_state_id)

        state = grouped_states[combined_state_id]
        state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            state["default_order_states"],
            split_bundle_direct_order_state((split.get("order") or [])),
            bundle_label,
        )
        append_bundle_state(
            state["replay_order_states"],
            split_bundle_direct_order_state((split.get("replay_order") or [])),
            bundle_label,
        )
        append_bundle_state(
            state["reset_order_states"],
            split_bundle_direct_order_state(((report.get("cache_reset") or {}).get("split") or {}).get("reset_order") or []),
            bundle_label,
        )
        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        state["default_order_fanout_present"] = len(state.get("default_order_states") or []) > 1
        state["replay_order_fanout_present"] = len(state.get("replay_order_states") or []) > 1
        state["reset_order_fanout_present"] = len(state.get("reset_order_states") or []) > 1
        state["multi_order_fanout_present"] = any(
            state.get(key, False)
            for key in [
                "default_order_fanout_present",
                "replay_order_fanout_present",
                "reset_order_fanout_present",
            ]
        )
        state["order_fanout_surfaces"] = order_fanout_surfaces(state)
        state["order_fanout_scope_label"] = render_order_fanout_scope_label(state["order_fanout_surfaces"])
        state["reset_only_order_fanout_present"] = state["order_fanout_surfaces"] == ["cache-reset"]
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
        state["multi_order_fanout_with_non_exact_maintained_query_two_family_state_present"] = (
            state.get("multi_order_fanout_present", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
        )

    return {
        "states": states,
        "shared_query_two_later_query_state_multi_order_fanout_present": any(
            state.get("multi_order_fanout_present", False) for state in states
        ),
        "shared_query_two_later_query_state_reset_only_order_fanout_present": any(
            state.get("reset_only_order_fanout_present", False) for state in states
        ),
        "shared_query_two_later_query_state_multi_order_fanout_with_non_exact_maintained_query_two_family_state_present": any(
            state.get("multi_order_fanout_with_non_exact_maintained_query_two_family_state_present", False)
            for state in states
        ),
    }


def summarize_split_bundle_query_two_later_query_reset_query_two_fanout(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
    cache_reset_query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)
    if cache_reset_query_two_alignment is None:
        cache_reset_query_two_alignment = summarize_split_bundle_cache_reset_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }
    cache_reset_query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (cache_reset_query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )
        split = report.get("split") or {}
        later_query_state = split_bundle_later_query_state(split)
        later_query_state_id = str(later_query_state.get("state_id") or "missing")
        combined_state_id = f"{query_two_state_id}\x1e{later_query_state_id}"
        cache_reset_query_two_state = cache_reset_query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
            },
        )

        if combined_state_id not in grouped_states:
            grouped_states[combined_state_id] = {
                "combined_state_id": combined_state_id,
                "query_two_state_id": query_two_state_id,
                "query_two_state_label": str(query_two_state.get("state_label") or "missing"),
                "later_query_state_id": later_query_state_id,
                "later_query_state_label": str(later_query_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "cache_reset_query_two_states": [],
                "maintained_query_two_family_states": [],
            }
            ordered_state_ids.append(combined_state_id)

        state = grouped_states[combined_state_id]
        state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            state["cache_reset_query_two_states"],
            {
                "state_id": str(cache_reset_query_two_state.get("state_id") or "missing"),
                "state_label": str(cache_reset_query_two_state.get("state_label") or "missing"),
            },
            bundle_label,
        )
        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        state["cache_reset_query_two_fanout_present"] = len(state.get("cache_reset_query_two_states") or []) > 1
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
        state["reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"] = (
            state.get("cache_reset_query_two_fanout_present", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
        )

    return {
        "states": states,
        "shared_query_two_later_query_state_reset_query_two_fanout_present": any(
            state.get("cache_reset_query_two_fanout_present", False) for state in states
        ),
        "shared_query_two_later_query_state_reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
    }


def summarize_split_bundle_query_two_later_query_reset_query_two_reset_order_fanout(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
    cache_reset_query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)
    if cache_reset_query_two_alignment is None:
        cache_reset_query_two_alignment = summarize_split_bundle_cache_reset_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }
    cache_reset_query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (cache_reset_query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )
        split = report.get("split") or {}
        later_query_state = split_bundle_later_query_state(split)
        later_query_state_id = str(later_query_state.get("state_id") or "missing")
        cache_reset_query_two_state = cache_reset_query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
            },
        )
        cache_reset_query_two_state_id = str(cache_reset_query_two_state.get("state_id") or "missing")
        combined_state_id = (
            f"{query_two_state_id}\x1e{later_query_state_id}\x1e{cache_reset_query_two_state_id}"
        )

        if combined_state_id not in grouped_states:
            grouped_states[combined_state_id] = {
                "combined_state_id": combined_state_id,
                "query_two_state_id": query_two_state_id,
                "query_two_state_label": str(query_two_state.get("state_label") or "missing"),
                "later_query_state_id": later_query_state_id,
                "later_query_state_label": str(later_query_state.get("state_label") or "missing"),
                "cache_reset_query_two_state_id": cache_reset_query_two_state_id,
                "cache_reset_query_two_state_label": str(
                    cache_reset_query_two_state.get("state_label") or "missing"
                ),
                "bundle_labels": [],
                "reset_order_states": [],
                "maintained_query_two_family_states": [],
            }
            ordered_state_ids.append(combined_state_id)

        state = grouped_states[combined_state_id]
        state["bundle_labels"].append(bundle_label)
        append_bundle_state(
            state["reset_order_states"],
            split_bundle_direct_order_state(((report.get("cache_reset") or {}).get("split") or {}).get("reset_order") or []),
            bundle_label,
        )
        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        state["reset_order_fanout_present"] = len(state.get("reset_order_states") or []) > 1
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
        state["reset_order_fanout_with_non_exact_maintained_query_two_family_state_present"] = (
            state.get("reset_order_fanout_present", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
        )

    return {
        "states": states,
        "shared_query_two_later_query_reset_query_two_state_reset_order_fanout_present": any(
            state.get("reset_order_fanout_present", False) for state in states
        ),
        "shared_query_two_later_query_reset_query_two_state_reset_order_fanout_with_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "reset_order_fanout_with_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
    }


def summarize_split_bundle_query_two_later_query_reset_branch_coupling(
    reports: list[dict[str, Any]],
    query_two_alignment: dict[str, Any] | None = None,
    cache_reset_query_two_alignment: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if query_two_alignment is None:
        query_two_alignment = summarize_split_bundle_query_two_alignment(reports)
    if cache_reset_query_two_alignment is None:
        cache_reset_query_two_alignment = summarize_split_bundle_cache_reset_query_two_alignment(reports)

    query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (query_two_alignment.get("bundle_summaries") or [])
    }
    cache_reset_query_two_by_bundle = {
        str(summary.get("bundle_label") or "<none>"): summary
        for summary in (cache_reset_query_two_alignment.get("bundle_summaries") or [])
    }

    grouped_states: dict[str, dict[str, Any]] = {}
    ordered_state_ids: list[str] = []

    for report in reports:
        bundle_label = split_bundle_label_from_report(report)
        query_two_state = query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
                "maintained_query_two_family_state": missing_surface_state(),
            },
        )
        query_two_state_id = str(query_two_state.get("state_id") or "missing")
        maintained_query_two_family_state = (
            query_two_state.get("maintained_query_two_family_state") or missing_surface_state()
        )
        split = report.get("split") or {}
        later_query_state = split_bundle_later_query_state(split)
        later_query_state_id = str(later_query_state.get("state_id") or "missing")
        combined_state_id = f"{query_two_state_id}\x1e{later_query_state_id}"
        cache_reset_query_two_state = cache_reset_query_two_by_bundle.get(
            bundle_label,
            {
                "state_id": "missing",
                "state_label": "missing",
            },
        )
        cache_reset_query_two_state_id = str(cache_reset_query_two_state.get("state_id") or "missing")
        reset_order_state = split_bundle_direct_order_state(
            ((report.get("cache_reset") or {}).get("split") or {}).get("reset_order") or []
        )

        if combined_state_id not in grouped_states:
            grouped_states[combined_state_id] = {
                "combined_state_id": combined_state_id,
                "query_two_state_id": query_two_state_id,
                "query_two_state_label": str(query_two_state.get("state_label") or "missing"),
                "later_query_state_id": later_query_state_id,
                "later_query_state_label": str(later_query_state.get("state_label") or "missing"),
                "bundle_labels": [],
                "reset_branches": [],
                "reset_order_states": [],
                "maintained_query_two_family_states": [],
            }
            ordered_state_ids.append(combined_state_id)

        state = grouped_states[combined_state_id]
        state["bundle_labels"].append(bundle_label)
        append_bundle_state(state["reset_order_states"], reset_order_state, bundle_label)
        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                state["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )

        reset_branch = next(
            (
                item
                for item in state["reset_branches"]
                if str(item.get("cache_reset_query_two_state_id") or "missing")
                == cache_reset_query_two_state_id
            ),
            None,
        )
        if reset_branch is None:
            reset_branch = {
                "cache_reset_query_two_state_id": cache_reset_query_two_state_id,
                "cache_reset_query_two_state_label": str(
                    cache_reset_query_two_state.get("state_label") or "missing"
                ),
                "bundle_labels": [],
                "reset_order_states": [],
                "maintained_query_two_family_states": [],
            }
            state["reset_branches"].append(reset_branch)
        reset_branch["bundle_labels"].append(bundle_label)
        append_bundle_state(reset_branch["reset_order_states"], reset_order_state, bundle_label)
        if maintained_query_two_family_state.get("has_any_surface"):
            append_bundle_state(
                reset_branch["maintained_query_two_family_states"],
                maintained_query_two_family_state,
                bundle_label,
            )

    states = [grouped_states[state_id] for state_id in ordered_state_ids]
    for state in states:
        reset_branches = state.get("reset_branches") or []
        for reset_branch in reset_branches:
            maintained_family_states = reset_branch.get("maintained_query_two_family_states") or []
            reset_branch["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
            reset_branch["all_bundles_same_maintained_query_two_family_state"] = (
                len(maintained_family_states) <= 1
            )
            reset_branch["maintained_query_two_family_fanout_present"] = (
                len(maintained_family_states) > 1
            )
            reset_branch["non_exact_maintained_query_two_family_state_present"] = any(
                not family_state.get("all_surfaces_exact", False)
                for family_state in maintained_family_states
            )
        reset_order_states = state.get("reset_order_states") or []
        state["cache_reset_query_two_fanout_present"] = len(reset_branches) > 1
        state["reset_order_fanout_present"] = len(reset_order_states) > 1
        state["all_reset_branches_single_order"] = all(
            len(branch.get("reset_order_states") or []) <= 1 for branch in reset_branches
        )
        unique_reset_branch_order_state_ids = {
            str((branch.get("reset_order_states") or [{}])[0].get("state_id") or "missing")
            for branch in reset_branches
            if len(branch.get("reset_order_states") or []) == 1
        }
        state["distinct_reset_order_per_reset_query_two_state"] = state.get(
            "all_reset_branches_single_order",
            False,
        ) and len(unique_reset_branch_order_state_ids) == len(reset_branches)
        maintained_family_states = state.get("maintained_query_two_family_states") or []
        state["has_maintained_query_two_family_annotations"] = bool(maintained_family_states)
        state["all_bundles_same_maintained_query_two_family_state"] = len(maintained_family_states) <= 1
        state["maintained_query_two_family_fanout_present"] = len(maintained_family_states) > 1
        state["non_exact_maintained_query_two_family_state_present"] = any(
            not family_state.get("all_surfaces_exact", False)
            for family_state in maintained_family_states
        )
        state["reset_branch_order_coupled"] = (
            state.get("cache_reset_query_two_fanout_present", False)
            and state.get("reset_order_fanout_present", False)
            and state.get("distinct_reset_order_per_reset_query_two_state", False)
        )
        state["reset_branch_order_coupled_with_non_exact_maintained_query_two_family_state_present"] = (
            state.get("reset_branch_order_coupled", False)
            and state.get("non_exact_maintained_query_two_family_state_present", False)
        )

    return {
        "states": states,
        "shared_query_two_later_query_state_reset_branch_order_coupled_present": any(
            state.get("reset_branch_order_coupled", False) for state in states
        ),
        "shared_query_two_later_query_state_reset_branch_order_coupled_with_non_exact_maintained_query_two_family_state_present": any(
            state.get(
                "reset_branch_order_coupled_with_non_exact_maintained_query_two_family_state_present",
                False,
            )
            for state in states
        ),
    }


def summarize_split_bundle_branch_selector_reports(
    reports: list[dict[str, Any]],
    previous_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    surfaces = [
        ("default_order", "default order"),
        ("replay_order", "qmd replay order"),
        ("smart_query_default_alignment", "smart-query/default-order alignment"),
        ("query_document_source", "query-document source"),
        ("query_document_second_query", "request query #2"),
        ("revealed_second_typed_query", "revealed query #2"),
        ("typed_plan_second_non_hyde_query", "typed-plan query #2"),
        ("reset_order", "cache-reset order"),
        ("reset_typed_plan_second_non_hyde_query", "cache-reset typed-plan query #2"),
    ]

    surface_summaries = [
        summarize_split_bundle_surface_reports(reports, surface_key=surface_key, label=label)
        for surface_key, label in surfaces
    ]

    stable_surface_summaries = [
        {
            "surface_key": str(summary.get("surface_key") or "missing"),
            "label": str(summary.get("label") or "<none>"),
            "state_count": int(summary.get("state_count") or len(summary.get("states") or [])),
            "bundle_fanout_counts": [int(count) for count in (summary.get("bundle_fanout_counts") or [])],
            "dominant_state_label_preview": summary.get("dominant_state_label_preview"),
            "dominant_state_bundle_count": int(summary.get("dominant_state_bundle_count") or 0),
            "top_state_bundle_count": int(summary.get("top_state_bundle_count") or 0),
            "top_state_tie_count": int(summary.get("top_state_tie_count") or 0),
        }
        for summary in surface_summaries
        if summary.get("all_bundles_same_state")
    ]
    varying_surface_summaries = [
        {
            "surface_key": str(summary.get("surface_key") or "missing"),
            "label": str(summary.get("label") or "<none>"),
            "state_count": int(summary.get("state_count") or len(summary.get("states") or [])),
            "bundle_fanout_counts": [int(count) for count in (summary.get("bundle_fanout_counts") or [])],
            "dominant_state_label_preview": summary.get("dominant_state_label_preview"),
            "dominant_state_bundle_count": int(summary.get("dominant_state_bundle_count") or 0),
            "top_state_bundle_count": int(summary.get("top_state_bundle_count") or 0),
            "top_state_tie_count": int(summary.get("top_state_tie_count") or 0),
        }
        for summary in surface_summaries
        if not summary.get("all_bundles_same_state")
    ]
    stable_surfaces = [summary["label"] for summary in stable_surface_summaries]
    varying_surfaces = [summary["label"] for summary in varying_surface_summaries]
    tracked_surface_count = len(surface_summaries)
    stable_surface_count = len(stable_surface_summaries)
    varying_surface_count = len(varying_surface_summaries)
    query_two_alignment = summarize_split_bundle_query_two_alignment(reports)
    cache_reset_query_two_alignment = summarize_split_bundle_cache_reset_query_two_alignment(reports)
    smart_query_default_alignment = summarize_split_bundle_smart_query_default_alignment(
        reports,
        query_two_alignment,
    )
    replay_order_default_order_query_two_correlation = summarize_split_bundle_replay_order_default_order_query_two_correlation(
        reports,
        query_two_alignment,
    )
    default_order_query_two_correlation = summarize_split_bundle_default_order_query_two_correlation(
        reports,
        query_two_alignment,
    )
    default_order_query_two_reset_order_correlation = summarize_split_bundle_default_order_query_two_reset_order_correlation(
        reports,
        query_two_alignment,
    )
    reset_order_default_order_query_two_correlation = summarize_split_bundle_reset_order_default_order_query_two_correlation(
        reports,
        query_two_alignment,
        cache_reset_query_two_alignment,
    )
    runtime_env_query_two_correlation = summarize_split_bundle_runtime_env_query_two_correlation(
        reports,
        query_two_alignment,
    )
    runtime_env_default_order_query_two_correlation = summarize_split_bundle_runtime_env_default_order_query_two_correlation(
        reports,
        query_two_alignment,
    )
    query_two_order_family_fanout = summarize_split_bundle_query_two_order_family_fanout(
        reports,
        query_two_alignment,
    )
    query_two_later_query_fanout = summarize_split_bundle_query_two_later_query_fanout(
        reports,
        query_two_alignment,
    )
    query_two_later_query_order_family_fanout = summarize_split_bundle_query_two_later_query_order_family_fanout(
        reports,
        query_two_alignment,
    )
    query_two_later_query_reset_query_two_fanout = summarize_split_bundle_query_two_later_query_reset_query_two_fanout(
        reports,
        query_two_alignment,
        cache_reset_query_two_alignment,
    )
    query_two_later_query_reset_query_two_reset_order_fanout = summarize_split_bundle_query_two_later_query_reset_query_two_reset_order_fanout(
        reports,
        query_two_alignment,
        cache_reset_query_two_alignment,
    )
    query_two_later_query_reset_branch_coupling = summarize_split_bundle_query_two_later_query_reset_branch_coupling(
        reports,
        query_two_alignment,
        cache_reset_query_two_alignment,
    )

    shared_source = next(
        (summary for summary in surface_summaries if summary.get("surface_key") == "query_document_source"),
        None,
    )
    default_order_summary = next(
        (summary for summary in surface_summaries if summary.get("surface_key") == "default_order"),
        None,
    )
    replay_order_summary = next(
        (summary for summary in surface_summaries if summary.get("surface_key") == "replay_order"),
        None,
    )
    reset_order_summary = next(
        (summary for summary in surface_summaries if summary.get("surface_key") == "reset_order"),
        None,
    )
    varying_query_two = [
        summary.get("label")
        for summary in surface_summaries
        if summary.get("surface_key")
        in {
            "query_document_second_query",
            "revealed_second_typed_query",
            "typed_plan_second_non_hyde_query",
        }
        and not summary.get("all_bundles_same_state")
    ]
    stable_reset_order_with_default_query_two_fanout_present = bool(
        reset_order_summary
        and reset_order_summary.get("all_bundles_same_state")
        and default_order_summary
        and not default_order_summary.get("all_bundles_same_state")
        and varying_query_two
    )
    stable_replay_order_with_default_query_two_fanout_present = bool(
        replay_order_summary
        and replay_order_summary.get("all_bundles_same_state")
        and default_order_summary
        and not default_order_summary.get("all_bundles_same_state")
        and varying_query_two
    )
    stable_reset_order_with_default_query_two_fanout_with_non_exact_maintained_query_two_family_state_present = (
        stable_reset_order_with_default_query_two_fanout_present
        and query_two_alignment.get("non_exact_maintained_query_two_family_state_present")
    )
    stable_replay_order_with_default_query_two_fanout_with_non_exact_maintained_query_two_family_state_present = (
        stable_replay_order_with_default_query_two_fanout_present
        and query_two_alignment.get("non_exact_maintained_query_two_family_state_present")
    )

    notes: list[str] = []
    if shared_source and shared_source.get("all_bundles_same_state") and varying_query_two:
        notes.append(
            "the same-path split bundles still share one replay/query-document source state, but they fan out again at default query #2 across request, revealed, and cached typed-plan surfaces"
        )
    if query_two_alignment.get("all_bundles_internally_aligned") and not query_two_alignment.get("all_bundles_same_state"):
        notes.append(
            "within each same-path split bundle, request/revealed/cached query #2 stay internally aligned, but the aligned query-#2 branch still flips across bundles, so the surviving selector remains upstream of a request-vs-typed-plan-only split"
        )
    if query_two_alignment.get("non_exact_maintained_query_two_family_state_present"):
        notes.append(
            "at least one internally aligned query-#2 state still only best-matches maintained replay/revealed/cached query-#2 families instead of exact-matching them, so same-path query-#2 lockstep is also non-closing evidence for the maintained default query-#2 seam"
        )
    if stable_replay_order_with_default_query_two_fanout_present:
        notes.append(
            "the same-path split bundles can still keep one qmd replay-order state while qmd default order and default query #2 fan out, so exact qmd replay overlap is also non-closing evidence for the upstream selector"
        )
    if stable_replay_order_with_default_query_two_fanout_with_non_exact_maintained_query_two_family_state_present:
        notes.append(
            "the same-path split bundles can still keep one qmd replay-order state while qmd default order and default query #2 fan out and only best-match maintained query-#2 families, so exact qmd replay overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if replay_order_default_order_query_two_correlation.get(
        "shared_replay_order_state_default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared qmd replay-order state still spans conflicting default-order states and conflicting internally aligned query-#2 branches even while exact-matching the same maintained query-#2 family, so exact qmd replay overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if stable_reset_order_with_default_query_two_fanout_present:
        notes.append(
            "the same-path split bundles can still keep one raw cache-reset order state while qmd default order and default query #2 fan out, so stable raw cache-reset order is also non-closing evidence for the upstream selector"
        )
    if stable_reset_order_with_default_query_two_fanout_with_non_exact_maintained_query_two_family_state_present:
        notes.append(
            "the same-path split bundles can still keep one raw cache-reset order state while qmd default order and default query #2 fan out and only best-match maintained query-#2 families, so stable raw cache-reset order is also non-closing evidence for the maintained default query-#2 seam"
        )
    if reset_order_default_order_query_two_correlation.get(
        "shared_reset_order_state_default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared cache-reset order state still spans conflicting default-order states and conflicting internally aligned query-#2 branches even while exact-matching the same maintained query-#2 family, so exact raw cache-reset-order overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if reset_order_default_order_query_two_correlation.get(
        "shared_reset_order_state_default_order_query_two_fanout_present"
    ):
        notes.append(
            "at least one shared cache-reset order state still spans conflicting default-order states and conflicting internally aligned query-#2 branches, so exact raw cache-reset-order overlap is also non-closing evidence for the upstream selector"
        )
    if reset_order_default_order_query_two_correlation.get(
        "shared_reset_order_state_default_order_query_two_reset_query_two_fanout_present"
    ):
        notes.append(
            "at least one shared cache-reset order state still spans conflicting default-order states, conflicting internally aligned query-#2 branches, and conflicting cache-reset query #2 branches, so exact raw cache-reset-order overlap is also non-closing evidence for the reset-side selector"
        )
    if reset_order_default_order_query_two_correlation.get(
        "shared_reset_order_state_default_order_query_two_maintained_query_two_family_fanout_present"
    ):
        notes.append(
            "at least one shared cache-reset order state still spans conflicting default-order states, conflicting internally aligned query-#2 branches, and conflicting maintained query-#2 family annotations, so exact raw cache-reset-order overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if reset_order_default_order_query_two_correlation.get(
        "shared_reset_order_state_default_order_query_two_reset_query_two_maintained_query_two_family_fanout_present"
    ):
        notes.append(
            "at least one shared cache-reset order state still spans conflicting default-order states, conflicting internally aligned query-#2 branches, conflicting cache-reset query #2 branches, and conflicting maintained query-#2 family annotations, so exact raw cache-reset-order overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if reset_order_default_order_query_two_correlation.get(
        "shared_reset_order_state_default_order_query_two_reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared cache-reset order state still spans conflicting default-order states, conflicting internally aligned query-#2 branches, and conflicting cache-reset query #2 branches while only best-matching maintained query-#2 families, so exact raw cache-reset-order overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif reset_order_default_order_query_two_correlation.get(
        "shared_reset_order_state_default_order_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared cache-reset order state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while only best-matching maintained query-#2 families, so exact raw cache-reset-order overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get("partial_exact_match_present"):
        notes.append(
            "at least one same-path split bundle now exact-matches smart-query default order while sibling bundles on the same edited tree still diverge across qmd default-order/query-#2 states, so one immediate smart-query-matching green bundle is also non-closing evidence for the upstream selector"
        )
    if smart_query_default_alignment.get("shared_smart_query_alignment_query_two_fanout_present"):
        notes.append(
            "at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches, so smart-query/default-order alignment is also non-closing evidence for the upstream selector"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_replay_order_matching_smart_query_default_order_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still exact-matches one qmd replay-order state while conflicting internally aligned query-#2 branches fan out, so even exact smart-query/qmd-replay overlap is also non-closing evidence for the upstream selector"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still exact-matches one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out, so even exact smart-query/qmd-after-reset overlap is also non-closing evidence for the upstream selector"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_query_document_source_and_shared_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still exact-matches one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and those bundles still share one replay/query-document source state while only best-matching one maintained query-#2 family across that fanout, so even exact smart-query/qmd-after-reset overlap plus stable replay-source provenance plus one shared best maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_query_document_source_and_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still exact-matches one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and those bundles still share one replay/query-document source state while exact-matching one maintained query-#2 family across that fanout, so even exact smart-query/qmd-after-reset overlap plus stable replay-source provenance plus shared exact maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_query_document_source_and_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still exact-matches one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and those bundles still share one replay/query-document source state while still sharing one maintained query-#2 family across that fanout, so even exact smart-query/qmd-after-reset overlap plus stable replay-source provenance plus shared maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_reset_order_matching_smart_query_default_order_and_shared_query_document_source_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still exact-matches one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and those bundles still share one replay/query-document source state, so even exact smart-query/qmd-after-reset overlap plus stable replay-source provenance is also non-closing evidence for the upstream selector"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_and_shared_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state and only best-match one maintained query-#2 family across that fanout, so even smart-query/default-order alignment plus stable replay-source provenance plus one shared best maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_and_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state and still exact-match one maintained query-#2 family across that fanout, so even smart-query/default-order alignment plus stable replay-source provenance plus shared exact maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_and_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state and still share one maintained query-#2 family across that fanout, so even smart-query/default-order alignment plus stable replay-source provenance plus shared maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_shared_query_document_source_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state, so even smart-query/default-order alignment plus stable replay-source provenance is also non-closing evidence for the upstream selector"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_exact_smart_query_replay_alignment_present"
    ) and not smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state already contains one bundle where smart-query default exact-matches qmd default and smart-query replay exact-matches qmd replay, but no bundle in that same green row exact-matches maintained qmd order and sibling bundles there still fan out across internally aligned query-#2 branches, so even that locally dual-aligned default/replay bundle is still non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while no bundle in that shared green row exact-matches maintained qmd order, so that smart-query-matching green family is also non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still lacks exact maintained qmd-order overlap even though that same green row already keeps one raw cache-reset order state and exact-matches one maintained query-#2 family across query-#2 fanout, so even that sharper exact local green family is still non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still lacks exact maintained qmd-order overlap even though that same green row already keeps one runtime-env focus-path state, one raw cache-reset order state, and exact-matches one maintained query-#2 family across query-#2 fanout, so even that host-sensitive sharper exact local green family is still non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still lacks exact maintained qmd-order overlap even though that same green row already keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out, so even that host-sensitive exact local green family is still non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_separate_stable_reset_order_present"
    ):
        notes.append(
            "the checked smart-query/default-order evidence still splits two sharper host-sensitive non-closing subcases across different rows: at least one exact green alignment row keeps one runtime-env focus-path state while still lacking exact maintained qmd-order overlap across query-#2 fanout, and at least one shared alignment state keeps stable raw cache-reset order across that fanout, but the raw cache-reset-order overlap still does not land on that same exact green row"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state already contains one bundle where qmd default, qmd replay, and raw cache-reset order all exact-match smart-query default order, but no bundle in that same green row exact-matches maintained qmd order and sibling bundles there still fan out across internally aligned query-#2 branches, so even that locally triple-aligned bundle is still non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_without_exact_maintained_reset_order_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state already contains one bundle where qmd default, qmd replay, and raw cache-reset order all exact-match smart-query default order, but no bundle in that same green row exact-matches maintained cache-reset order and sibling bundles there still fan out across internally aligned query-#2 branches, so even that locally triple-aligned bundle still leaves maintained reset-family drift visible beneath the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_and_separate_non_exact_reset_snapback_present"
    ):
        notes.append(
            "the checked smart-query/default-order evidence now also contains a sharper same-family split: at least one locally dual-aligned row already exact-matches smart-query/qmd default order, exact-matches smart-query/qmd replay, and still sends qmd-after-reset back to that same smart-query/default row, while a separate non-exact row still sends qmd-after-reset back there even though qmd default no longer exact-matches smart-query default and qmd replay no longer exact-matches smart-query replay, so that greener local row is still non-closing evidence for qmd default/replay/reset branch fanout rather than a stable smart-query closure"
        )
    if smart_query_default_alignment.get(
        "shared_exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_and_separate_non_exact_reset_snapback_present"
    ):
        notes.append(
            "the same checked family also keeps the reset-side residual explicit: even on the locally green reset-snapback row where qmd default and qmd replay already exact-match smart-query and qmd-after-reset returns to that same smart-query/default row, no bundle in that green row exact-matches maintained cache-reset order, and a separate non-exact sibling row still snaps qmd-after-reset back there too, so the remaining reset seam is maintained reset-family drift rather than a local qmd-after-reset mismatch"
        )
    if smart_query_default_alignment.get(
        "shared_exact_smart_query_default_alignment_with_separate_non_exact_smart_query_replay_alignment_present"
    ):
        notes.append(
            "the checked smart-query/default-order evidence now also contains the same-family default-vs-replay tradeoff seen in live reruns: at least one non-exact row already exact-matches smart-query/qmd replay while a separate exact local green row exact-matches smart-query/qmd default order even though qmd replay no longer exact-matches smart-query there, so replay closure and default closure are still splitting across sibling rows instead of landing on one stable bundle"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_and_separate_exact_maintained_default_order_state_present"
    ):
        notes.append(
            "the checked smart-query/default-order evidence still splits two sharper green subcases across different rows: at least one exact green alignment row already contains one locally triple-aligned smart-query/qmd-default/qmd-replay/qmd-after-reset bundle, and at least one shared alignment row exact-matches maintained qmd order across query-#2 fanout, but that exact maintained-order overlap still does not land on the same triple-aligned green row"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_replay_and_reset_order_matching_smart_query_default_order_present"
    ):
        notes.append(
            "the checked smart-query/default-order evidence still splits two tempting greener subcases across different rows: at least one exact green alignment row exact-matches smart-query/qmd default order and one qmd replay-order state across query-#2 fanout, and at least one shared alignment row exact-matches one raw cache-reset order state there, but that exact smart-query/qmd-after-reset overlap still does not land on the same exact green replay row"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_reset_order_matching_smart_query_default_order_present"
    ):
        notes.append(
            "the checked smart-query/default-order evidence still splits two tempting green subcases across different rows: at least one exact green alignment row exact-matches smart-query/qmd default order across query-#2 fanout, and at least one shared alignment row exact-matches one raw cache-reset order state there, but that exact smart-query/qmd-after-reset overlap still does not land on the same exact green row"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_exact_maintained_default_order_state_present"
    ):
        notes.append(
            "the checked smart-query/default-order evidence still splits two tempting green subcases across different rows: at least one exact green alignment row exact-matches smart-query/qmd default order across query-#2 fanout, and at least one shared alignment row exact-matches maintained qmd order there, but that exact maintained-order overlap still does not land on the same exact green row"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still lacks exact maintained qmd-order overlap even though that same green row already keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out and only best-matches the same maintained query-#2 family, so even that host-sensitive exact local green family is still non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still lacks exact maintained qmd-order overlap even though that same green row already keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out and exact-matches the same maintained query-#2 family, so even that host-sensitive exact local green family is still non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_without_exact_maintained_default_order_state_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still lacks exact maintained qmd-order overlap even though that same green row already keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out and still shares the same maintained query-#2 family, so even that host-sensitive exact local green family is still non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_stable_runtime_env_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out, so even that exact local green family is still non-closing evidence for the host-sensitive upstream selector"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_stable_runtime_env_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out, so smart-query/default-order alignment plus stable runtime-env focus is also non-closing evidence for the host-sensitive upstream selector"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_stable_runtime_env_state_and_shared_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out and only best-match the same maintained query-#2 family, so even that exact local green family is still non-closing evidence for the maintained host-sensitive query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_stable_runtime_env_state_and_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out and still exact-matches the same maintained query-#2 family, so even that exact local green family is still non-closing evidence for the maintained host-sensitive query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_stable_runtime_env_state_and_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still keeps one runtime-env focus-path state while conflicting internally aligned query-#2 branches fan out and still shares the same maintained query-#2 family, so even that exact local green family is still non-closing evidence for the maintained host-sensitive query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still keeps one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out, so smart-query/default-order alignment plus stable raw cache-reset order is also non-closing evidence for the upstream selector"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still keeps one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and only best-match maintained query-#2 families, so smart-query/default-order alignment plus stable raw cache-reset order is also non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still keeps one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and those branches only best-match the same maintained query-#2 family, so even smart-query/default-order alignment plus stable raw cache-reset order plus one shared best maintained match is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still keeps one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and those branches still exact-match one maintained query-#2 family, so even smart-query/default-order alignment plus stable raw cache-reset order plus that shared exact maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_stable_reset_order_and_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still keeps one raw cache-reset order state while conflicting internally aligned query-#2 branches fan out and those branches still share one maintained query-#2 family, so even smart-query/default-order alignment plus stable raw cache-reset order plus that shared maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_non_exact_maintained_query_two_family_states_present"
    ):
        notes.append(
            "the checked smart-query/default-order alignment family still splits the two sharper non-closing subcases across different rows: at least one shared alignment state keeps stable raw cache-reset order across query-#2 fanout, and at least one shared alignment state only best-matches one maintained query-#2 family across that fanout, but no single shared alignment row does both at once"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_exact_maintained_query_two_family_states_present"
    ):
        notes.append(
            "the checked smart-query/default-order alignment family still splits the two sharper non-closing subcases across different rows: at least one shared alignment state keeps stable raw cache-reset order across query-#2 fanout, and at least one shared alignment state still exact-matches one maintained query-#2 family across that fanout, but no single shared alignment row does both at once"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_separate_stable_reset_order_and_shared_maintained_query_two_family_states_present"
    ):
        notes.append(
            "the checked smart-query/default-order alignment family still splits the two sharper non-closing subcases across different rows: at least one shared alignment state keeps stable raw cache-reset order across query-#2 fanout, and at least one shared alignment state still shares one maintained query-#2 family across that fanout, but no single shared alignment row does both at once"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_maintained_query_two_family_fanout_present"
    ):
        if smart_query_default_alignment.get(
            "smart_query_alignment_non_exact_maintained_query_two_family_state_present"
        ):
            notes.append(
                "at least one shared smart-query/default-order alignment state still spans conflicting maintained query-#2 family annotations while only best-matching maintained query-#2 families, so smart-query/default-order alignment is also non-closing evidence for the maintained default query-#2 seam"
            )
        else:
            notes.append(
                "at least one shared smart-query/default-order alignment state still spans conflicting maintained query-#2 family annotations, so smart-query/default-order alignment is also non-closing evidence for the maintained default query-#2 seam"
            )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while those branches only best-match the same maintained query-#2 family, so even one shared best maintained match is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while those branches still exact-match one maintained query-#2 family, so even that shared exact maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared smart-query/default-order alignment state still spans conflicting internally aligned query-#2 branches while those branches still share one maintained query-#2 family, so even that shared maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "the checked smart-query/default-order alignment family still shares one maintained query-#2 family across query-#2 fanout, but it still lacks both stable raw cache-reset-order overlap and shared exact maintained-family overlap, so that shared maintained-family overlap is still non-closing evidence for the maintained default query-#2 seam"
        )
    if smart_query_default_alignment.get(
        "shared_smart_query_alignment_exact_match_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one exact smart-query/default-order alignment state still shares one maintained query-#2 family across query-#2 fanout while lacking both stable raw cache-reset-order overlap and shared exact maintained-family overlap, so even that exact local green family is still non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_shared_exact_maintained_query_two_family_state_without_stable_reset_order_present"
    ):
        notes.append(
            "the checked smart-query/default-order alignment family still exact-matches one maintained query-#2 family across query-#2 fanout, but it still lacks stable raw cache-reset-order overlap on that same family, so that shared exact maintained-family overlap is still non-closing evidence for the maintained default query-#2 seam"
        )
    elif smart_query_default_alignment.get(
        "shared_smart_query_alignment_query_two_fanout_with_shared_maintained_query_two_family_state_without_stable_reset_order_present"
    ):
        notes.append(
            "the checked smart-query/default-order alignment family still shares one maintained query-#2 family across query-#2 fanout, but it still lacks stable raw cache-reset-order overlap on that same family, so that shared maintained-family overlap is still non-closing evidence for the maintained default query-#2 seam"
        )
    if default_order_query_two_correlation.get("shared_default_order_state_fanout_present"):
        notes.append(
            "at least one shared default-order state still fans out across conflicting internally aligned query-#2 branches, so final-order overlap is also non-closing evidence for the upstream selector"
        )
    if default_order_query_two_correlation.get(
        "shared_default_order_state_maintained_query_two_family_fanout_present"
    ):
        notes.append(
            "at least one shared default-order state still fans out across conflicting maintained query-#2 family annotations, so final-order overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if default_order_query_two_reset_order_correlation.get(
        "shared_default_order_state_query_two_reset_order_fanout_present"
    ):
        notes.append(
            "at least one shared default-order state still spans conflicting internally aligned query-#2 branches and conflicting cache-reset order states, so exact maintained-order overlap is also non-closing evidence for the upstream selector"
        )
    if default_order_query_two_reset_order_correlation.get(
        "shared_default_order_state_query_two_reset_order_fanout_with_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared default-order state still spans conflicting internally aligned query-#2 branches and conflicting cache-reset order states while only best-matching maintained query-#2 families, so exact maintained-order overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif default_order_query_two_reset_order_correlation.get(
        "shared_default_order_state_query_two_reset_order_fanout_with_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared default-order state still spans conflicting internally aligned query-#2 branches and conflicting cache-reset order states while exact-matching one maintained query-#2 family across that fanout, so exact maintained-order overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif default_order_query_two_reset_order_correlation.get(
        "shared_default_order_state_query_two_reset_order_fanout_with_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared default-order state still spans conflicting internally aligned query-#2 branches and conflicting cache-reset order states while still sharing one maintained query-#2 family across that fanout, so exact maintained-order overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if default_order_query_two_reset_order_correlation.get(
        "shared_default_order_state_query_two_reset_order_coupled_present"
    ):
        notes.append(
            "at least one shared default-order state still keeps each conflicting query-#2 branch on its own cache-reset order, so even one-to-one query-#2→cache-reset-order coupling is also non-closing evidence for the upstream selector"
        )
    if default_order_query_two_reset_order_correlation.get(
        "shared_default_order_state_query_two_reset_order_coupled_with_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared default-order state still keeps each conflicting query-#2 branch on its own cache-reset order while only best-matching maintained query-#2 families, so even one-to-one query-#2→cache-reset-order coupling is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif default_order_query_two_reset_order_correlation.get(
        "shared_default_order_state_query_two_reset_order_coupled_with_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared default-order state still keeps each conflicting query-#2 branch on its own cache-reset order while exact-matching one maintained query-#2 family across that fanout, so even one-to-one query-#2→cache-reset-order coupling is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif default_order_query_two_reset_order_correlation.get(
        "shared_default_order_state_query_two_reset_order_coupled_with_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared default-order state still keeps each conflicting query-#2 branch on its own cache-reset order while still sharing one maintained query-#2 family across that fanout, so even one-to-one query-#2→cache-reset-order coupling is also non-closing evidence for the maintained default query-#2 seam"
        )
    if runtime_env_query_two_correlation.get("shared_runtime_env_state_fanout_present"):
        notes.append(
            "at least one shared runtime-env path state still fans out across conflicting internally aligned query-#2 branches, so the remaining HOME/XDG path drift is also non-closing evidence for the upstream selector"
        )
    if runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_fanout_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches, so even stable runtime-env focus is also non-closing evidence for the host-sensitive maintained-order/query-#2 selector"
        )
    if runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_query_document_source_and_shared_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state and only best-match one maintained query-#2 family across that fanout, so even stable runtime-env focus plus stable replay-source provenance plus one shared best maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_query_document_source_and_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state and still exact-match one maintained query-#2 family across that fanout, so even stable runtime-env focus plus stable replay-source provenance plus shared exact maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_query_document_source_and_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state and still share one maintained query-#2 family across that fanout, so even stable runtime-env focus plus stable replay-source provenance plus shared maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_query_document_source_state_present"
    ) and not runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_query_document_source_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state, so even stable runtime-env focus plus stable replay-source provenance is also non-closing evidence for the host-sensitive upstream selector"
        )
    if runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_query_document_source_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while those bundles still share one replay/query-document source state and a shared default-order row already keeps stable raw cache-reset order across that fanout, so even stable runtime-env focus plus stable replay-source provenance plus stable raw cache-reset order is also non-closing evidence for the host-sensitive upstream selector"
        )
    if runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while a shared default-order row already keeps stable raw cache-reset order and those branches only best-match one maintained query-#2 family across that fanout, so even stable runtime-env focus plus stable raw cache-reset order plus one shared best maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while a shared default-order row already keeps stable raw cache-reset order and those branches still exact-match one maintained query-#2 family across that fanout, so even stable runtime-env focus plus stable raw cache-reset order plus shared exact maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_and_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while a shared default-order row already keeps stable raw cache-reset order and those branches still share one maintained query-#2 family across that fanout, so even stable runtime-env focus plus stable raw cache-reset order plus shared maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_stable_reset_order_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while a shared default-order row already keeps stable raw cache-reset order across that query-#2 fanout, so even stable runtime-env focus plus stable raw cache-reset order is also non-closing evidence for the maintained default query-#2 seam"
        )
    if runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_reset_order_coupled_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while a shared default-order row already keeps one-to-one query-#2→cache-reset-order coupling, so even stable runtime-env focus still leaves an exposed reset-branch residual under the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_reset_order_fanout_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while cache-reset order also fans out beneath a shared default-order row, so even stable runtime-env focus does not yet isolate the residual above the reset step"
        )
    if runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while only best-matching one maintained query-#2 family across that fanout, so even stable runtime-env focus plus shared best maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while exact-matching one maintained query-#2 family across that fanout, so even stable runtime-env focus plus shared exact maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_fanout_with_shared_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while still sharing one maintained query-#2 family across that fanout, so even stable runtime-env focus plus shared maintained-family overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting internally aligned query-#2 branches while only best-matching maintained query-#2 families, so even stable runtime-env focus is also non-closing evidence for the maintained default query-#2 seam"
        )
    elif runtime_env_default_order_query_two_correlation.get(
        "shared_runtime_env_state_default_order_query_two_maintained_query_two_family_fanout_present"
    ):
        notes.append(
            "at least one shared runtime-env path state still spans conflicting default-order states and conflicting maintained query-#2 family annotations, so even stable runtime-env focus is also non-closing evidence for the maintained default query-#2 seam"
        )
    if query_two_order_family_fanout.get("shared_query_two_state_multi_order_fanout_present"):
        notes.append(
            "at least one internally aligned query-#2 state still fans out across multiple default/replay/reset order families, so exact aligned query-#2 overlap is also non-closing evidence for the upstream selector"
        )
    if query_two_order_family_fanout.get(
        "shared_query_two_state_multi_order_fanout_with_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one internally aligned query-#2 state still fans out across multiple default/replay/reset order families while only best-matching maintained query-#2 families, so exact aligned query-#2 overlap is also non-closing evidence for the maintained default query-#2 seam"
        )
    if query_two_later_query_fanout.get("shared_query_two_state_later_query_fanout_present"):
        notes.append(
            "at least one internally aligned query-#2 state still fans out across later query-count or post-query-#2 query-tail families, so the surviving selector is not limited to choosing query #2 alone"
        )
    if query_two_later_query_fanout.get("shared_query_two_state_later_query_branch_fanout_present"):
        notes.append(
            "at least one internally aligned query-#2 state already splits at the first post-query-#2 query across request/revealed/typed-plan later-query surfaces, so the active same-path seam is a later-query branch choice rather than only deeper tail drift"
        )
    if query_two_later_query_fanout.get("shared_query_two_state_deeper_later_query_fanout_present"):
        notes.append(
            "at least one internally aligned query-#2 state still stays aligned at the first post-query-#2 query while later query-count or deeper post-query-#2 tails fan out, so that same-path seam is visible only deeper in later-query drift rather than as an immediate later-query branch choice"
        )
    if query_two_later_query_fanout.get("shared_query_two_state_tail_only_later_query_fanout_present"):
        notes.append(
            "at least one internally aligned query-#2 state still keeps query-count fixed while post-query-#2 tails fan out, so that branch stays explainable as later-tail drift rather than a later query-count split"
        )
    if query_two_later_query_order_family_fanout.get("shared_query_two_later_query_state_multi_order_fanout_present"):
        notes.append(
            "at least one internally aligned query-#2 state still keeps query-count and post-query-#2 tails aligned while default/replay/reset order families fan out, so even a fully aligned later-query family is still non-closing evidence for the upstream selector"
        )
    if query_two_later_query_order_family_fanout.get(
        "shared_query_two_later_query_state_multi_order_fanout_with_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one internally aligned query-#2 state still keeps query-count and post-query-#2 tails aligned while default/replay/reset order families fan out and only best-matches maintained query-#2 families, so even a fully aligned later-query family is also non-closing evidence for the maintained default query-#2 seam"
        )
    if query_two_later_query_order_family_fanout.get("shared_query_two_later_query_state_reset_only_order_fanout_present"):
        notes.append(
            "at least one internally aligned query-#2 state still keeps later-query state aligned while default and replay order stay fixed but cache-reset order fans out, so the remaining direct-order drift is already isolated to the reset step"
        )
    if query_two_later_query_reset_query_two_fanout.get("shared_query_two_later_query_state_reset_query_two_fanout_present"):
        notes.append(
            "at least one internally aligned query-#2 state still keeps later-query state aligned while cache-reset query #2 itself fans out across revealed/typed-plan surfaces, so the reset residual is not limited to order selection alone"
        )
    if query_two_later_query_reset_query_two_fanout.get(
        "shared_query_two_later_query_state_reset_query_two_fanout_with_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one internally aligned query-#2 state still keeps later-query state aligned while cache-reset query #2 itself fans out and only best-matches maintained query-#2 families, so even the reset-query-#2 split is also non-closing evidence for the maintained default query-#2 seam"
        )
    if query_two_later_query_reset_query_two_reset_order_fanout.get("shared_query_two_later_query_reset_query_two_state_reset_order_fanout_present"):
        notes.append(
            "at least one internally aligned query-#2 state still keeps later-query state and cache-reset query #2 aligned while cache-reset order fans out, so even the conditioned reset branch is still non-closing evidence for the upstream selector"
        )
    if query_two_later_query_reset_query_two_reset_order_fanout.get(
        "shared_query_two_later_query_reset_query_two_state_reset_order_fanout_with_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one internally aligned query-#2 state still keeps later-query state and cache-reset query #2 aligned while cache-reset order fans out and only best-matches maintained query-#2 families, so even the conditioned reset branch is also non-closing evidence for the maintained default query-#2 seam"
        )
    if query_two_later_query_reset_branch_coupling.get("shared_query_two_later_query_state_reset_branch_order_coupled_present"):
        notes.append(
            "at least one internally aligned query-#2 state still keeps later-query state aligned while each cache-reset query-#2 branch carries its own reset order, so the active same-path reset residual is now isolated to choosing a cache-reset branch with order coupled downstream"
        )
    if query_two_later_query_reset_branch_coupling.get(
        "shared_query_two_later_query_state_reset_branch_order_coupled_with_non_exact_maintained_query_two_family_state_present"
    ):
        notes.append(
            "at least one internally aligned query-#2 state still keeps later-query state aligned while each cache-reset query-#2 branch carries its own reset order and only best-matches maintained query-#2 families, so even the isolated reset-branch selector is also non-closing evidence for the maintained default query-#2 seam"
        )

    seam_buckets = summarize_branch_selector_seam_buckets(
        surface_summaries=surface_summaries,
        query_two_alignment=query_two_alignment,
        replay_order_default_order_query_two_correlation=replay_order_default_order_query_two_correlation,
        default_order_query_two_correlation=default_order_query_two_correlation,
        default_order_query_two_reset_order_correlation=default_order_query_two_reset_order_correlation,
        reset_order_default_order_query_two_correlation=reset_order_default_order_query_two_correlation,
        runtime_env_default_order_query_two_correlation=runtime_env_default_order_query_two_correlation,
        query_two_later_query_fanout=query_two_later_query_fanout,
        query_two_later_query_order_family_fanout=query_two_later_query_order_family_fanout,
        query_two_later_query_reset_query_two_fanout=query_two_later_query_reset_query_two_fanout,
        query_two_later_query_reset_query_two_reset_order_fanout=query_two_later_query_reset_query_two_reset_order_fanout,
        query_two_later_query_reset_branch_coupling=query_two_later_query_reset_branch_coupling,
    )
    family_decision_memo = summarize_branch_selector_family_decision_memo(
        seam_buckets=seam_buckets,
        notes=notes,
    )
    runtime_retarget_gate = summarize_branch_selector_runtime_retarget_gate(
        seam_buckets=seam_buckets,
        family_decision_memo=family_decision_memo,
    )
    compatibility_target_narrowing = summarize_branch_selector_compatibility_target_narrowing(
        seam_buckets=seam_buckets,
        surface_summaries=surface_summaries,
        query_two_alignment=query_two_alignment,
        query_two_later_query_fanout=query_two_later_query_fanout,
        family_decision_memo=family_decision_memo,
        runtime_retarget_gate=runtime_retarget_gate,
    )
    compatibility_target_contract_continuity = summarize_branch_selector_compatibility_target_contract_continuity(
        compatibility_target_narrowing,
        previous_summary,
    )
    compatibility_target_freeze_gate = summarize_branch_selector_compatibility_target_freeze_gate(
        compatibility_target_narrowing,
        compatibility_target_contract_continuity,
    )
    freeze_vs_runtime_decision = summarize_branch_selector_freeze_vs_runtime_decision(
        runtime_retarget_gate,
        compatibility_target_narrowing,
        compatibility_target_freeze_gate,
    )
    latest_local_smart_query_red_anchor = summarize_latest_local_smart_query_red_anchor(
        reports
    )

    return {
        "maintained_report_dir": str(reports[0].get("maintained_report_dir") or "<none>") if reports else "<none>",
        "split_bundle_dirs": [str(report.get("split_bundle_dir") or "<none>") for report in reports],
        "bundle_labels": [split_bundle_label_from_report(report) for report in reports],
        "surface_summaries": surface_summaries,
        "query_two_alignment": query_two_alignment,
        "smart_query_default_alignment": smart_query_default_alignment,
        "replay_order_default_order_query_two_correlation": replay_order_default_order_query_two_correlation,
        "default_order_query_two_correlation": default_order_query_two_correlation,
        "default_order_query_two_reset_order_correlation": default_order_query_two_reset_order_correlation,
        "reset_order_default_order_query_two_correlation": reset_order_default_order_query_two_correlation,
        "runtime_env_query_two_correlation": runtime_env_query_two_correlation,
        "runtime_env_default_order_query_two_correlation": runtime_env_default_order_query_two_correlation,
        "query_two_order_family_fanout": query_two_order_family_fanout,
        "query_two_later_query_fanout": query_two_later_query_fanout,
        "query_two_later_query_order_family_fanout": query_two_later_query_order_family_fanout,
        "query_two_later_query_reset_query_two_fanout": query_two_later_query_reset_query_two_fanout,
        "query_two_later_query_reset_query_two_reset_order_fanout": query_two_later_query_reset_query_two_reset_order_fanout,
        "query_two_later_query_reset_branch_coupling": query_two_later_query_reset_branch_coupling,
        "stable_replay_order_with_default_query_two_fanout_present": stable_replay_order_with_default_query_two_fanout_present,
        "stable_replay_order_with_default_query_two_fanout_with_non_exact_maintained_query_two_family_state_present": stable_replay_order_with_default_query_two_fanout_with_non_exact_maintained_query_two_family_state_present,
        "stable_reset_order_with_default_query_two_fanout_present": stable_reset_order_with_default_query_two_fanout_present,
        "stable_reset_order_with_default_query_two_fanout_with_non_exact_maintained_query_two_family_state_present": stable_reset_order_with_default_query_two_fanout_with_non_exact_maintained_query_two_family_state_present,
        "tracked_surface_count": tracked_surface_count,
        "stable_surface_count": stable_surface_count,
        "varying_surface_count": varying_surface_count,
        "stable_surfaces": stable_surfaces,
        "varying_surfaces": varying_surfaces,
        "stable_surface_summaries": stable_surface_summaries,
        "varying_surface_summaries": varying_surface_summaries,
        "seam_buckets": seam_buckets,
        "family_decision_memo": family_decision_memo,
        "runtime_retarget_gate": runtime_retarget_gate,
        "compatibility_target_narrowing": compatibility_target_narrowing,
        "compatibility_target_contract_continuity": compatibility_target_contract_continuity,
        "compatibility_target_freeze_gate": compatibility_target_freeze_gate,
        "freeze_vs_runtime_decision": freeze_vs_runtime_decision,
        "latest_local_smart_query_red_anchor": latest_local_smart_query_red_anchor,
        "notes": notes,
    }


def render_split_bundle_branch_selector_summary(summary: dict[str, Any]) -> str:
    lines = [
        "same-path split bundle branch-selector summary",
        f"maintained report: {summary.get('maintained_report_dir', '<none>')}",
        f"split bundles: {', '.join(summary.get('bundle_labels') or ['<none>'])}",
    ]

    def render_contract_detail_suffix(status: Any, bundle_count: Any) -> str:
        normalized_status = str(status or "<none>")
        try:
            normalized_bundle_count = int(bundle_count or 0)
        except (TypeError, ValueError):
            normalized_bundle_count = 0
        bundle_label = "bundle" if normalized_bundle_count == 1 else "bundles"
        return f" [{normalized_status}; {normalized_bundle_count} {bundle_label}]"

    input_compatibility = summary.get("input_split_bundle_compatibility") or {}
    if input_compatibility:
        compatible_bundle_count = int(input_compatibility.get("compatible_bundle_count") or 0)
        provided_bundle_count = int(input_compatibility.get("provided_bundle_count") or 0)
        incompatible_bundle_summaries = input_compatibility.get("incompatible_bundle_summaries") or []
        line = f"input split bundles: using {compatible_bundle_count}/{provided_bundle_count} bundles with the required qmd-state snapshot layout"
        if incompatible_bundle_summaries:
            rendered_incompatible = render_incompatible_split_bundle_layout_summaries(incompatible_bundle_summaries)
            line += f"; skipped incompatible bundles: {rendered_incompatible}"
        command_capture_compatible_bundle_count = int(
            input_compatibility.get("command_capture_compatible_bundle_count") or 0
        )
        command_capture_incompatible_bundle_summaries = (
            input_compatibility.get("command_capture_incompatible_bundle_summaries") or []
        )
        selection_mode = str(input_compatibility.get("selection_mode") or "required-layout")
        requested_selection_mode = str(
            input_compatibility.get("requested_selection_mode") or selection_mode
        )
        if selection_mode == "require-command-capture-compatible":
            line += (
                f"; required command-capture-compatible subset: "
                f"{command_capture_compatible_bundle_count}/{compatible_bundle_count} compatible bundles matched"
            )
            if command_capture_incompatible_bundle_summaries:
                rendered_command_capture_incompatible = render_incompatible_split_bundle_command_capture_summaries(
                    command_capture_incompatible_bundle_summaries
                )
                line += (
                    "; skipped command-capture-legacy compatible bundles: "
                    f"{rendered_command_capture_incompatible}"
                )
        elif selection_mode == "prefer-command-capture-compatible":
            line += (
                f"; selected command-capture-compatible subset: "
                f"{command_capture_compatible_bundle_count}/{compatible_bundle_count} compatible bundles"
            )
            if command_capture_incompatible_bundle_summaries:
                rendered_command_capture_incompatible = render_incompatible_split_bundle_command_capture_summaries(
                    command_capture_incompatible_bundle_summaries
                )
                line += (
                    "; skipped command-capture-legacy compatible bundles: "
                    f"{rendered_command_capture_incompatible}"
                )
        elif requested_selection_mode == "prefer-command-capture-compatible":
            line += (
                "; requested command-capture-compatible subset unavailable: "
                f"{command_capture_compatible_bundle_count}/{compatible_bundle_count} compatible bundles matched; "
                "kept all compatible bundles"
            )
            if command_capture_incompatible_bundle_summaries:
                rendered_command_capture_incompatible = render_incompatible_split_bundle_command_capture_summaries(
                    command_capture_incompatible_bundle_summaries
                )
                line += (
                    "; command-capture-legacy compatible bundles kept in fallback set: "
                    f"{rendered_command_capture_incompatible}"
                )
        elif command_capture_compatible_bundle_count or command_capture_incompatible_bundle_summaries:
            line += (
                f"; command-capture-compatible subset available: "
                f"{command_capture_compatible_bundle_count}/{compatible_bundle_count} compatible bundles"
            )
            if command_capture_incompatible_bundle_summaries:
                rendered_command_capture_incompatible = render_incompatible_split_bundle_command_capture_summaries(
                    command_capture_incompatible_bundle_summaries
                )
                line += (
                    "; command-capture-legacy compatible bundles: "
                    f"{rendered_command_capture_incompatible}"
                )
        lines.append(line)

    latest_local_smart_query_red_anchor = summary.get("latest_local_smart_query_red_anchor") or {}
    if latest_local_smart_query_red_anchor:
        lines.append("latest local smart-query-red anchor:")
        lines.append(
            f"- status: {latest_local_smart_query_red_anchor.get('status', '<none>')}"
        )
        lines.append(
            f"- bundle: {latest_local_smart_query_red_anchor.get('bundle_label', '<none>')}"
        )
        earlier_locally_green_bundle_labels = (
            latest_local_smart_query_red_anchor.get("earlier_locally_green_bundle_labels")
            or []
        )
        if earlier_locally_green_bundle_labels:
            lines.append(
                "- earlier locally greener siblings: "
                f"{', '.join(str(label) for label in earlier_locally_green_bundle_labels)}"
            )
        reopened_local_review_lines = (
            latest_local_smart_query_red_anchor.get("reopened_local_review_lines") or []
        )
        if reopened_local_review_lines:
            lines.append(
                "- reopened local smart-query seams: "
                f"{render_surface_list([str(line) for line in reopened_local_review_lines])}"
            )
        previous_locally_red_anchor_bundle_label = str(
            latest_local_smart_query_red_anchor.get("previous_locally_red_anchor_bundle_label")
            or ""
        ).strip()
        if previous_locally_red_anchor_bundle_label:
            lines.append(
                "- previous locally red anchor: "
                f"{previous_locally_red_anchor_bundle_label}"
            )
        shared_reopened_local_bucket_labels = (
            latest_local_smart_query_red_anchor.get("shared_reopened_local_bucket_labels")
            or []
        )
        if shared_reopened_local_bucket_labels:
            lines.append(
                "- still reopened since previous red anchor: "
                f"{render_surface_list([str(label) for label in shared_reopened_local_bucket_labels])}"
            )
        locally_resolved_since_previous_red_anchor_bucket_labels = (
            latest_local_smart_query_red_anchor.get(
                "locally_resolved_since_previous_red_anchor_bucket_labels"
            )
            or []
        )
        if locally_resolved_since_previous_red_anchor_bucket_labels:
            lines.append(
                "- locally resolved since previous red anchor: "
                f"{render_surface_list([str(label) for label in locally_resolved_since_previous_red_anchor_bucket_labels])}"
            )
        newly_reopened_since_previous_red_anchor_bucket_labels = (
            latest_local_smart_query_red_anchor.get(
                "newly_reopened_since_previous_red_anchor_bucket_labels"
            )
            or []
        )
        if newly_reopened_since_previous_red_anchor_bucket_labels:
            lines.append(
                "- newly reopened since previous red anchor: "
                f"{render_surface_list([str(label) for label in newly_reopened_since_previous_red_anchor_bucket_labels])}"
            )
        if latest_local_smart_query_red_anchor.get("previous_locally_red_anchor_summary"):
            lines.append(
                "- previous red-anchor transition: "
                f"{latest_local_smart_query_red_anchor.get('previous_locally_red_anchor_summary')}"
            )
        if latest_local_smart_query_red_anchor.get("summary"):
            lines.append(
                f"- summary: {latest_local_smart_query_red_anchor.get('summary')}"
            )
        if latest_local_smart_query_red_anchor.get("authority_note"):
            lines.append(
                f"- authority note: {latest_local_smart_query_red_anchor.get('authority_note')}"
            )

    stable_surfaces = summary.get("stable_surfaces") or []
    varying_surfaces = summary.get("varying_surfaces") or []
    stable_surface_summaries = summary.get("stable_surface_summaries") or []
    varying_surface_summaries = summary.get("varying_surface_summaries") or []
    tracked_surface_count = int(summary.get("tracked_surface_count") or (len(stable_surfaces) + len(varying_surfaces)))
    stable_surface_count = int(summary.get("stable_surface_count") or len(stable_surfaces))
    varying_surface_count = int(summary.get("varying_surface_count") or len(varying_surfaces))
    lines.append(
        f"stable surfaces ({stable_surface_count}/{tracked_surface_count}): "
        f"{render_surface_state_count_summaries(stable_surface_summaries, stable_surfaces)}"
    )
    lines.append(
        f"varying surfaces ({varying_surface_count}/{tracked_surface_count}): "
        f"{render_surface_state_count_summaries(varying_surface_summaries, varying_surfaces)}"
    )

    family_decision_memo = summary.get("family_decision_memo") or {}
    if family_decision_memo:
        lines.append("family decision memo:")
        lines.append(
            f"- classification: {family_decision_memo.get('classification', '<none>')}"
        )
        if family_decision_memo.get("summary"):
            lines.append(f"- summary: {family_decision_memo.get('summary')}")
        open_bucket_labels = family_decision_memo.get("open_bucket_labels") or []
        if open_bucket_labels:
            lines.append(f"- open seam buckets: {', '.join(open_bucket_labels)}")
        for evidence_note in family_decision_memo.get("evidence_notes") or []:
            lines.append(f"- evidence: {evidence_note}")
        if family_decision_memo.get("next_action"):
            lines.append(f"- next action: {family_decision_memo.get('next_action')}")

    runtime_retarget_gate = summary.get("runtime_retarget_gate") or {}
    if runtime_retarget_gate:
        lines.append(
            "runtime-retarget gate: "
            f"{runtime_retarget_gate.get('status', '<none>')} "
            f"(allow_runtime_retarget={'yes' if runtime_retarget_gate.get('allow_runtime_retarget') else 'no'})"
        )
        if runtime_retarget_gate.get("summary"):
            lines.append(f"- {runtime_retarget_gate.get('summary')}")
        blocking_bucket_labels = runtime_retarget_gate.get("blocking_bucket_labels") or []
        if blocking_bucket_labels:
            lines.append(f"- blocking seam buckets: {', '.join(blocking_bucket_labels)}")
        blocking_bucket_review_lines = runtime_retarget_gate.get("blocking_bucket_review_lines") or []
        if blocking_bucket_review_lines:
            lines.append(
                "- blocking seam review lines: "
                f"{render_surface_list([str(line) for line in blocking_bucket_review_lines])}"
            )
        if runtime_retarget_gate.get("required_condition"):
            lines.append(f"- rule: {runtime_retarget_gate.get('required_condition')}")

    compatibility_target_narrowing = summary.get("compatibility_target_narrowing") or {}
    if compatibility_target_narrowing:
        lines.append("compatibility-target narrowing:")
        lines.append(
            f"- status: {compatibility_target_narrowing.get('status', '<none>')}"
        )
        if compatibility_target_narrowing.get("summary"):
            lines.append(f"- summary: {compatibility_target_narrowing.get('summary')}")
        candidate_bucket_labels = compatibility_target_narrowing.get("candidate_bucket_labels") or []
        if candidate_bucket_labels:
            lines.append(f"- ready buckets: {', '.join(candidate_bucket_labels)}")
        unresolved_bucket_labels = compatibility_target_narrowing.get("unresolved_bucket_labels") or []
        if unresolved_bucket_labels:
            lines.append(f"- unresolved buckets: {', '.join(unresolved_bucket_labels)}")
        open_bucket_count = int(compatibility_target_narrowing.get("open_bucket_count") or 0)
        ready_bucket_count = int(compatibility_target_narrowing.get("ready_bucket_count") or 0)
        if open_bucket_count > 0:
            lines.append(f"- bucket coverage: {ready_bucket_count}/{open_bucket_count} open buckets")
        lines.append(
            f"- freeze-ready: {'yes' if compatibility_target_narrowing.get('freeze_ready') else 'no'}"
        )
        contract_status = compatibility_target_narrowing.get("contract_status")
        if contract_status:
            lines.append(f"- contract status: {contract_status}")
        if compatibility_target_narrowing.get("contract_summary"):
            lines.append(f"- contract summary: {compatibility_target_narrowing.get('contract_summary')}")
        if compatibility_target_narrowing.get("contract_key"):
            lines.append(f"- contract key: {compatibility_target_narrowing.get('contract_key')}")
        contract_state_map = compatibility_target_narrowing.get("contract_state_map") or {}
        if contract_state_map:
            lines.append(
                f"- contract state map: exact bucket labels preserved for {len(contract_state_map)} bucket{'s' if len(contract_state_map) != 1 else ''}"
            )
        bucket_contracts = compatibility_target_narrowing.get("bucket_contracts") or []
        if bucket_contracts:
            lines.append("- proposed target contract:")
            for contract in bucket_contracts:
                bundle_count = int(contract.get("bundle_count") or 0)
                rendered_state = render_branch_selector_compatibility_target_contract_state(
                    contract.get("state_label_preview") or contract.get("state_label") or "<none>",
                    context_bucket_label=contract.get("context_bucket_label"),
                    context_state_label=contract.get("context_state_label_preview")
                    or contract.get("context_state_label"),
                )
                contract_line = (
                    f"  - {contract.get('bucket_label', '<none>')} => "
                    f"{rendered_state} "
                    f"[{contract.get('candidate_status', '<none>')}"
                )
                if bundle_count > 0:
                    bundle_label = "bundle" if bundle_count == 1 else "bundles"
                    contract_line += f"; {bundle_count} {bundle_label}"
                contract_line += "]"
                lines.append(contract_line)
        for candidate in compatibility_target_narrowing.get("bucket_candidates") or []:
            candidate_line = (
                f"- {candidate.get('bucket_label', '<none>')}: {candidate.get('status', '<none>')}"
            )
            if candidate.get("state_label_preview") and int(candidate.get("bundle_count") or 0) > 0:
                bundle_count = int(candidate.get("bundle_count") or 0)
                bundle_label = "bundle" if bundle_count == 1 else "bundles"
                rendered_state = render_branch_selector_compatibility_target_contract_state(
                    candidate.get("state_label_preview"),
                    context_bucket_label=candidate.get("context_bucket_label"),
                    context_state_label=candidate.get("context_state_label_preview")
                    or candidate.get("context_state_label"),
                )
                candidate_line += (
                    f" -> {rendered_state} "
                    f"[{bundle_count} {bundle_label}]"
                )
            if candidate.get("summary"):
                candidate_line += f" ({candidate.get('summary')})"
            lines.append(candidate_line)
        if compatibility_target_narrowing.get("contract_next_action"):
            lines.append(f"- contract next action: {compatibility_target_narrowing.get('contract_next_action')}")
        if compatibility_target_narrowing.get("next_action"):
            lines.append(f"- next action: {compatibility_target_narrowing.get('next_action')}")

    compatibility_target_contract_continuity = summary.get("compatibility_target_contract_continuity") or {}
    if compatibility_target_contract_continuity:
        lines.append("compatibility-target continuity:")
        lines.append(
            f"- status: {compatibility_target_contract_continuity.get('status', '<none>')}"
        )
        lines.append(
            f"- exact match: {'yes' if compatibility_target_contract_continuity.get('exact_match') else 'no'}"
        )
        if compatibility_target_contract_continuity.get("summary"):
            lines.append(f"- summary: {compatibility_target_contract_continuity.get('summary')}")
        if compatibility_target_contract_continuity.get("status_reason"):
            lines.append(
                f"- reason: {compatibility_target_contract_continuity.get('status_reason')}"
            )
        previous_contract_status = compatibility_target_contract_continuity.get("previous_contract_status")
        current_contract_status = compatibility_target_contract_continuity.get("current_contract_status")
        if previous_contract_status or current_contract_status:
            lines.append(
                "- contract status transition: "
                f"{previous_contract_status or '<none>'} -> {current_contract_status or '<none>'}"
            )
        current_state_map_source = compatibility_target_contract_continuity.get("current_state_map_source")
        previous_state_map_source = compatibility_target_contract_continuity.get("previous_state_map_source")
        if current_state_map_source or previous_state_map_source:
            lines.append(
                "- state map sources: "
                f"previous={previous_state_map_source or '<none>'}, current={current_state_map_source or '<none>'}"
            )
        context_sensitive_bucket_keys = compatibility_target_contract_continuity.get("context_sensitive_bucket_keys") or []
        if context_sensitive_bucket_keys:
            lines.append(
                "- context-sensitive buckets: "
                f"{', '.join(context_sensitive_bucket_keys)}"
            )
            lines.append(
                "- branch-context completeness: "
                f"previous={'yes' if compatibility_target_contract_continuity.get('previous_context_metadata_complete') else 'no'}, "
                f"current={'yes' if compatibility_target_contract_continuity.get('current_context_metadata_complete') else 'no'}"
            )
        previous_missing_context_metadata_bucket_keys = (
            compatibility_target_contract_continuity.get("previous_missing_context_metadata_bucket_keys") or []
        )
        if previous_missing_context_metadata_bucket_keys:
            lines.append(
                "- previous missing context buckets: "
                f"{', '.join(previous_missing_context_metadata_bucket_keys)}"
            )
        current_missing_context_metadata_bucket_keys = (
            compatibility_target_contract_continuity.get("current_missing_context_metadata_bucket_keys") or []
        )
        if current_missing_context_metadata_bucket_keys:
            lines.append(
                "- current missing context buckets: "
                f"{', '.join(current_missing_context_metadata_bucket_keys)}"
            )
        missing_context_metadata_bucket_keys = compatibility_target_contract_continuity.get("missing_context_metadata_bucket_keys") or []
        if missing_context_metadata_bucket_keys:
            lines.append(
                "- missing context metadata buckets: "
                f"{', '.join(missing_context_metadata_bucket_keys)}"
            )
        changed_bucket_details = [
            detail
            for detail in (compatibility_target_contract_continuity.get("changed_bucket_details") or [])
            if isinstance(detail, dict)
        ]
        stored_exact_changed_bucket_lines = (
            compatibility_target_contract_continuity.get("exact_changed_bucket_lines")
        )
        changed_bucket_keys = resolve_branch_selector_compatibility_target_contract_changed_bucket_keys(
            stored_keys=compatibility_target_contract_continuity.get("changed_bucket_keys"),
            stored_lines=stored_exact_changed_bucket_lines,
            changed_bucket_details=changed_bucket_details,
        )
        changed_bucket_detail_coverage_complete = (
            summarize_branch_selector_compatibility_target_contract_changed_bucket_detail_coverage_complete(
                changed_bucket_keys,
                changed_bucket_details,
            )
        )
        if changed_bucket_keys:
            lines.append(f"- changed buckets: {', '.join(changed_bucket_keys)}")
        metadata_only_changed_bucket_keys = (
            resolve_branch_selector_compatibility_target_contract_metadata_only_changed_bucket_keys(
                stored_keys=compatibility_target_contract_continuity.get(
                    "metadata_only_changed_bucket_keys"
                ),
                changed_bucket_details=changed_bucket_details,
                prefer_stored_backfill=not changed_bucket_detail_coverage_complete,
            )
        )
        representative_state_changed_bucket_keys = (
            resolve_branch_selector_compatibility_target_contract_representative_state_changed_bucket_keys(
                stored_keys=compatibility_target_contract_continuity.get(
                    "representative_state_changed_bucket_keys"
                ),
                changed_bucket_details=changed_bucket_details,
                prefer_stored_backfill=not changed_bucket_detail_coverage_complete,
            )
        )
        change_classification_detail_complete = (
            summarize_branch_selector_compatibility_target_contract_change_classification_detail_complete(
                changed_bucket_details
            )
        )
        change_classification_source = (
            resolve_branch_selector_compatibility_target_contract_change_classification_source(
                changed_bucket_details=changed_bucket_details,
                stored_metadata_only_changed_bucket_keys=compatibility_target_contract_continuity.get(
                    "metadata_only_changed_bucket_keys"
                ),
                stored_representative_state_changed_bucket_keys=compatibility_target_contract_continuity.get(
                    "representative_state_changed_bucket_keys"
                ),
            )
        )
        added_bucket_details = [
            detail
            for detail in (compatibility_target_contract_continuity.get("added_bucket_details") or [])
            if isinstance(detail, dict)
        ]
        added_bucket_keys = resolve_branch_selector_compatibility_target_contract_bucket_keys(
            stored_keys=compatibility_target_contract_continuity.get("added_bucket_keys"),
            bucket_details=added_bucket_details,
        )
        removed_bucket_details = [
            detail
            for detail in (compatibility_target_contract_continuity.get("removed_bucket_details") or [])
            if isinstance(detail, dict)
        ]
        removed_bucket_keys = resolve_branch_selector_compatibility_target_contract_bucket_keys(
            stored_keys=compatibility_target_contract_continuity.get("removed_bucket_keys"),
            bucket_details=removed_bucket_details,
        )
        continuity_status = str(compatibility_target_contract_continuity.get("status") or "<none>")
        if continuity_status == "contract_changed":
            contract_change_signal = summarize_branch_selector_compatibility_target_contract_change_signal(
                status=continuity_status,
                added_bucket_keys=added_bucket_keys,
                removed_bucket_keys=removed_bucket_keys,
                changed_bucket_keys=changed_bucket_keys,
                metadata_only_changed_bucket_keys=metadata_only_changed_bucket_keys,
                representative_state_changed_bucket_keys=representative_state_changed_bucket_keys,
            )
        else:
            contract_change_signal = str(
                compatibility_target_contract_continuity.get("contract_change_signal") or "<none>"
            )
        if contract_change_signal != "<none>":
            lines.append(f"- contract change signal: {contract_change_signal}")
        if metadata_only_changed_bucket_keys:
            lines.append(
                "- metadata-only changed buckets: "
                f"{', '.join(metadata_only_changed_bucket_keys)}"
            )
        if representative_state_changed_bucket_keys:
            lines.append(
                "- representative-state changed buckets: "
                f"{', '.join(representative_state_changed_bucket_keys)}"
            )
        if change_classification_source != "<none>" or changed_bucket_keys:
            lines.append(
                "- change classification source: "
                f"{change_classification_source} "
                f"(detail-complete={'yes' if change_classification_detail_complete else 'no'})"
            )
        changed_bucket_count = resolve_branch_selector_compatibility_target_contract_bucket_count(
            stored_count=compatibility_target_contract_continuity.get("changed_bucket_count"),
            bucket_keys=changed_bucket_keys,
            prefer_recomputed_count=bool(changed_bucket_details),
        )
        metadata_only_changed_bucket_count = resolve_branch_selector_compatibility_target_contract_bucket_count(
            stored_count=compatibility_target_contract_continuity.get(
                "metadata_only_changed_bucket_count"
            ),
            bucket_keys=metadata_only_changed_bucket_keys,
            prefer_recomputed_count=bool(changed_bucket_details),
        )
        representative_state_changed_bucket_count = resolve_branch_selector_compatibility_target_contract_bucket_count(
            stored_count=compatibility_target_contract_continuity.get(
                "representative_state_changed_bucket_count"
            ),
            bucket_keys=representative_state_changed_bucket_keys,
            prefer_recomputed_count=bool(changed_bucket_details),
        )
        if changed_bucket_count or metadata_only_changed_bucket_count or representative_state_changed_bucket_count:
            lines.append(
                "- changed bucket counts: "
                f"total={changed_bucket_count}, metadata-only={metadata_only_changed_bucket_count}, "
                f"representative-state={representative_state_changed_bucket_count}"
            )
        changed_field_counts = resolve_branch_selector_compatibility_target_contract_changed_field_counts(
            stored_counts=compatibility_target_contract_continuity.get("changed_field_counts"),
            changed_bucket_details=changed_bucket_details,
        )
        rendered_changed_field_counts = render_branch_selector_compatibility_target_contract_changed_field_counts(
            changed_field_counts
        )
        if rendered_changed_field_counts:
            lines.append(f"- changed field counts: {rendered_changed_field_counts}")
        changed_field_profile = resolve_branch_selector_compatibility_target_contract_changed_field_profile(
            stored_profile=compatibility_target_contract_continuity.get("changed_field_profile"),
            changed_field_counts=changed_field_counts,
        )
        if changed_field_profile != "<none>":
            lines.append(f"- changed field profile: {changed_field_profile}")
        changed_bucket_transition_summary_map = (
            resolve_branch_selector_compatibility_target_contract_changed_bucket_transition_summary_map(
                stored_summary_map=compatibility_target_contract_continuity.get(
                    "changed_bucket_transition_summary_map"
                ),
                changed_bucket_details=changed_bucket_details,
                bucket_keys=changed_bucket_keys,
            )
        )
        changed_bucket_transition_summaries = (
            resolve_branch_selector_compatibility_target_contract_changed_bucket_transition_summaries(
                stored_summaries=compatibility_target_contract_continuity.get(
                    "changed_bucket_transition_summaries"
                ),
                changed_bucket_details=changed_bucket_details,
                changed_bucket_transition_summary_map=changed_bucket_transition_summary_map,
                bucket_keys=changed_bucket_keys,
            )
        )
        change_review_summary = resolve_branch_selector_compatibility_target_contract_change_review_summary(
            stored_summary=compatibility_target_contract_continuity.get("change_review_summary"),
            changed_field_profile=changed_field_profile,
            changed_field_counts=changed_field_counts,
            changed_bucket_transition_summaries=changed_bucket_transition_summaries,
        )
        if change_review_summary != "<none>":
            lines.append(f"- change review summary: {change_review_summary}")
        if changed_bucket_transition_summaries:
            lines.append(
                "- changed bucket transitions: "
                f"{render_surface_list(changed_bucket_transition_summaries)}"
            )
        exact_changed_bucket_lines = resolve_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
            stored_lines=stored_exact_changed_bucket_lines,
            changed_bucket_transition_summary_map=changed_bucket_transition_summary_map,
            bucket_keys=changed_bucket_keys,
        )
        if exact_changed_bucket_lines:
            lines.append(
                "- exact changed bucket lines: "
                f"{render_surface_list(exact_changed_bucket_lines)}"
            )
        focus_changed_bucket_transition_lines = (
            resolve_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
                stored_lines=compatibility_target_contract_continuity.get(
                    "focus_changed_bucket_transition_lines"
                ),
                changed_bucket_transition_summary_map=changed_bucket_transition_summary_map,
                bucket_keys=COMPATIBILITY_TARGET_CONTINUITY_FOCUS_BUCKET_KEYS,
            )
        )
        if focus_changed_bucket_transition_lines:
            lines.append(
                "- focus continuity lines: "
                f"{render_surface_list(focus_changed_bucket_transition_lines)}"
            )
        focus_change_review_summary = (
            resolve_branch_selector_compatibility_target_contract_focus_change_review_summary(
                stored_summary=compatibility_target_contract_continuity.get("focus_change_review_summary"),
                changed_field_profile=changed_field_profile,
                changed_field_counts=changed_field_counts,
                focus_changed_bucket_transition_lines=focus_changed_bucket_transition_lines,
                exact_changed_bucket_lines=exact_changed_bucket_lines,
            )
        )
        if focus_change_review_summary != "<none>":
            lines.append(f"- focus change review summary: {focus_change_review_summary}")
        for detail in changed_bucket_details:
            changed_field_labels = str(detail.get("changed_field_labels") or "<none>")
            changed_field_transitions = [
                str(transition)
                for transition in (detail.get("changed_field_transitions") or [])
                if str(transition)
            ]
            changed_field_suffix = ""
            if changed_field_labels != "<none>":
                changed_field_suffix = f" (changed: {changed_field_labels})"
            if changed_field_transitions:
                changed_field_suffix = (
                    f"{changed_field_suffix[:-1]}; values: {'; '.join(changed_field_transitions)})"
                    if changed_field_suffix
                    else f" (values: {'; '.join(changed_field_transitions)})"
                )
            previous_rendered_state = render_branch_selector_compatibility_target_contract_state(
                detail.get("previous_state_label", "<none>"),
                context_bucket_label=detail.get("previous_context_bucket_label"),
                context_state_label=detail.get("previous_context_state_label"),
            )
            current_rendered_state = render_branch_selector_compatibility_target_contract_state(
                detail.get("current_state_label", "<none>"),
                context_bucket_label=detail.get("current_context_bucket_label"),
                context_state_label=detail.get("current_context_state_label"),
            )
            lines.append(
                "  - "
                f"{detail.get('bucket_label', detail.get('bucket_key', '<none>'))}: "
                f"{previous_rendered_state}"
                f"{render_contract_detail_suffix(detail.get('previous_candidate_status'), detail.get('previous_bundle_count'))}"
                " -> "
                f"{current_rendered_state}"
                f"{render_contract_detail_suffix(detail.get('current_candidate_status'), detail.get('current_bundle_count'))}"
                f"{changed_field_suffix}"
            )
        if added_bucket_keys:
            lines.append(f"- added buckets: {', '.join(added_bucket_keys)}")
        for detail in added_bucket_details:
            current_rendered_state = render_branch_selector_compatibility_target_contract_state(
                detail.get("current_state_label", "<none>"),
                context_bucket_label=detail.get("current_context_bucket_label"),
                context_state_label=detail.get("current_context_state_label"),
            )
            lines.append(
                "  - "
                f"{detail.get('bucket_label', detail.get('bucket_key', '<none>'))}: "
                f"{current_rendered_state}"
                f"{render_contract_detail_suffix(detail.get('current_candidate_status'), detail.get('current_bundle_count'))}"
            )
        if removed_bucket_keys:
            lines.append(f"- removed buckets: {', '.join(removed_bucket_keys)}")
        for detail in removed_bucket_details:
            previous_rendered_state = render_branch_selector_compatibility_target_contract_state(
                detail.get("previous_state_label", "<none>"),
                context_bucket_label=detail.get("previous_context_bucket_label"),
                context_state_label=detail.get("previous_context_state_label"),
            )
            lines.append(
                "  - "
                f"{detail.get('bucket_label', detail.get('bucket_key', '<none>'))}: "
                f"{previous_rendered_state}"
                f"{render_contract_detail_suffix(detail.get('previous_candidate_status'), detail.get('previous_bundle_count'))}"
            )
        if compatibility_target_contract_continuity.get("previous_contract_key"):
            lines.append(
                f"- previous contract key: {compatibility_target_contract_continuity.get('previous_contract_key')}"
            )
        if compatibility_target_contract_continuity.get("next_action"):
            lines.append(
                f"- next action: {compatibility_target_contract_continuity.get('next_action')}"
            )

    compatibility_target_freeze_gate = summary.get("compatibility_target_freeze_gate") or {}
    if compatibility_target_freeze_gate:
        lines.append(
            "compatibility-target freeze gate: "
            f"{compatibility_target_freeze_gate.get('status', '<none>')} "
            f"(allow_freeze={'yes' if compatibility_target_freeze_gate.get('allow_freeze') else 'no'})"
        )
        if compatibility_target_freeze_gate.get("summary"):
            lines.append(f"- {compatibility_target_freeze_gate.get('summary')}")
        if compatibility_target_freeze_gate.get("review_as_fresh_contract"):
            lines.append("- review posture: treat the current narrowed target as a fresh contract before freezing it")
        if compatibility_target_freeze_gate.get("contract_status"):
            lines.append(
                f"- contract status: {compatibility_target_freeze_gate.get('contract_status')}"
            )
        if compatibility_target_freeze_gate.get("continuity_status"):
            lines.append(
                f"- continuity status: {compatibility_target_freeze_gate.get('continuity_status')}"
            )
        if compatibility_target_freeze_gate.get("continuity_reason"):
            lines.append(
                f"- continuity reason: {compatibility_target_freeze_gate.get('continuity_reason')}"
            )
        freeze_gate_context_sensitive_bucket_keys = (
            compatibility_target_freeze_gate.get("context_sensitive_bucket_keys") or []
        )
        if freeze_gate_context_sensitive_bucket_keys:
            lines.append(
                "- context-sensitive buckets: "
                f"{', '.join(str(bucket_key) for bucket_key in freeze_gate_context_sensitive_bucket_keys)}"
            )
            lines.append(
                "- branch-context completeness: "
                f"previous={'yes' if compatibility_target_freeze_gate.get('previous_context_metadata_complete') else 'no'}, "
                f"current={'yes' if compatibility_target_freeze_gate.get('current_context_metadata_complete') else 'no'}"
            )
        freeze_gate_previous_missing_context_metadata_bucket_keys = (
            compatibility_target_freeze_gate.get("previous_missing_context_metadata_bucket_keys")
            or []
        )
        if freeze_gate_previous_missing_context_metadata_bucket_keys:
            lines.append(
                "- previous missing context buckets: "
                f"{', '.join(str(bucket_key) for bucket_key in freeze_gate_previous_missing_context_metadata_bucket_keys)}"
            )
        freeze_gate_current_missing_context_metadata_bucket_keys = (
            compatibility_target_freeze_gate.get("current_missing_context_metadata_bucket_keys")
            or []
        )
        if freeze_gate_current_missing_context_metadata_bucket_keys:
            lines.append(
                "- current missing context buckets: "
                f"{', '.join(str(bucket_key) for bucket_key in freeze_gate_current_missing_context_metadata_bucket_keys)}"
            )
        freeze_gate_missing_context_metadata_bucket_keys = (
            compatibility_target_freeze_gate.get("missing_context_metadata_bucket_keys") or []
        )
        if freeze_gate_missing_context_metadata_bucket_keys:
            lines.append(
                "- missing context metadata buckets: "
                f"{', '.join(str(bucket_key) for bucket_key in freeze_gate_missing_context_metadata_bucket_keys)}"
            )
        freeze_gate_changed_bucket_details = [
            detail
            for detail in (compatibility_target_freeze_gate.get("changed_bucket_details") or [])
            if isinstance(detail, dict)
        ]
        freeze_gate_stored_exact_changed_bucket_lines = (
            compatibility_target_freeze_gate.get("exact_changed_bucket_lines")
        )
        freeze_gate_changed_bucket_keys = resolve_branch_selector_compatibility_target_contract_changed_bucket_keys(
            stored_keys=compatibility_target_freeze_gate.get("changed_bucket_keys"),
            stored_lines=freeze_gate_stored_exact_changed_bucket_lines,
            changed_bucket_details=freeze_gate_changed_bucket_details,
        )
        freeze_gate_changed_bucket_detail_coverage_complete = (
            summarize_branch_selector_compatibility_target_contract_changed_bucket_detail_coverage_complete(
                freeze_gate_changed_bucket_keys,
                freeze_gate_changed_bucket_details,
            )
        )
        freeze_gate_metadata_only_changed_bucket_keys = (
            resolve_branch_selector_compatibility_target_contract_metadata_only_changed_bucket_keys(
                stored_keys=compatibility_target_freeze_gate.get(
                    "metadata_only_changed_bucket_keys"
                ),
                changed_bucket_details=freeze_gate_changed_bucket_details,
                prefer_stored_backfill=not freeze_gate_changed_bucket_detail_coverage_complete,
            )
        )
        freeze_gate_representative_state_changed_bucket_keys = (
            resolve_branch_selector_compatibility_target_contract_representative_state_changed_bucket_keys(
                stored_keys=compatibility_target_freeze_gate.get(
                    "representative_state_changed_bucket_keys"
                ),
                changed_bucket_details=freeze_gate_changed_bucket_details,
                prefer_stored_backfill=not freeze_gate_changed_bucket_detail_coverage_complete,
            )
        )
        freeze_gate_change_classification_detail_complete = (
            summarize_branch_selector_compatibility_target_contract_change_classification_detail_complete(
                freeze_gate_changed_bucket_details
            )
        )
        freeze_gate_change_classification_source = (
            resolve_branch_selector_compatibility_target_contract_change_classification_source(
                changed_bucket_details=freeze_gate_changed_bucket_details,
                stored_metadata_only_changed_bucket_keys=compatibility_target_freeze_gate.get(
                    "metadata_only_changed_bucket_keys"
                ),
                stored_representative_state_changed_bucket_keys=compatibility_target_freeze_gate.get(
                    "representative_state_changed_bucket_keys"
                ),
            )
        )
        if str(compatibility_target_freeze_gate.get("continuity_status") or "<none>") == "contract_changed":
            freeze_gate_contract_change_signal = summarize_branch_selector_compatibility_target_contract_change_signal(
                status="contract_changed",
                changed_bucket_keys=freeze_gate_changed_bucket_keys,
                metadata_only_changed_bucket_keys=freeze_gate_metadata_only_changed_bucket_keys,
                representative_state_changed_bucket_keys=freeze_gate_representative_state_changed_bucket_keys,
            )
        else:
            freeze_gate_contract_change_signal = "<none>"
        if freeze_gate_contract_change_signal == "<none>":
            freeze_gate_contract_change_signal = str(
                compatibility_target_freeze_gate.get("contract_change_signal") or "<none>"
            )
        if freeze_gate_contract_change_signal not in {None, "<none>"}:
            lines.append(
                f"- contract change signal: {freeze_gate_contract_change_signal}"
            )
        if freeze_gate_changed_bucket_keys:
            lines.append(
                f"- changed buckets: {render_surface_list(freeze_gate_changed_bucket_keys)}"
            )
        if freeze_gate_metadata_only_changed_bucket_keys:
            lines.append(
                "- metadata-only changed buckets: "
                f"{render_surface_list(freeze_gate_metadata_only_changed_bucket_keys)}"
            )
        if freeze_gate_representative_state_changed_bucket_keys:
            lines.append(
                "- representative-state changed buckets: "
                f"{render_surface_list(freeze_gate_representative_state_changed_bucket_keys)}"
            )
        if (
            freeze_gate_change_classification_source != "<none>"
            or freeze_gate_changed_bucket_keys
        ):
            lines.append(
                "- change classification source: "
                f"{freeze_gate_change_classification_source} "
                f"(detail-complete={'yes' if freeze_gate_change_classification_detail_complete else 'no'})"
            )
        freeze_gate_changed_bucket_count = resolve_branch_selector_compatibility_target_contract_bucket_count(
            stored_count=compatibility_target_freeze_gate.get("changed_bucket_count"),
            bucket_keys=freeze_gate_changed_bucket_keys,
            prefer_recomputed_count=bool(freeze_gate_changed_bucket_details),
        )
        freeze_gate_metadata_only_changed_bucket_count = resolve_branch_selector_compatibility_target_contract_bucket_count(
            stored_count=compatibility_target_freeze_gate.get("metadata_only_changed_bucket_count"),
            bucket_keys=freeze_gate_metadata_only_changed_bucket_keys,
            prefer_recomputed_count=bool(freeze_gate_changed_bucket_details),
        )
        freeze_gate_representative_state_changed_bucket_count = resolve_branch_selector_compatibility_target_contract_bucket_count(
            stored_count=compatibility_target_freeze_gate.get("representative_state_changed_bucket_count"),
            bucket_keys=freeze_gate_representative_state_changed_bucket_keys,
            prefer_recomputed_count=bool(freeze_gate_changed_bucket_details),
        )
        if (
            freeze_gate_changed_bucket_count
            or freeze_gate_metadata_only_changed_bucket_count
            or freeze_gate_representative_state_changed_bucket_count
        ):
            lines.append(
                "- changed bucket counts: "
                f"total={freeze_gate_changed_bucket_count}, "
                f"metadata-only={freeze_gate_metadata_only_changed_bucket_count}, "
                f"representative-state={freeze_gate_representative_state_changed_bucket_count}"
            )
        freeze_gate_changed_field_counts = (
            resolve_branch_selector_compatibility_target_contract_changed_field_counts(
                stored_counts=compatibility_target_freeze_gate.get("changed_field_counts"),
                changed_bucket_details=freeze_gate_changed_bucket_details,
            )
        )
        rendered_freeze_gate_changed_field_counts = (
            render_branch_selector_compatibility_target_contract_changed_field_counts(
                freeze_gate_changed_field_counts
            )
        )
        if rendered_freeze_gate_changed_field_counts:
            lines.append(
                f"- changed field counts: {rendered_freeze_gate_changed_field_counts}"
            )
        freeze_gate_changed_field_profile = (
            resolve_branch_selector_compatibility_target_contract_changed_field_profile(
                stored_profile=compatibility_target_freeze_gate.get("changed_field_profile"),
                changed_field_counts=freeze_gate_changed_field_counts,
            )
        )
        if freeze_gate_changed_field_profile != "<none>":
            lines.append(f"- changed field profile: {freeze_gate_changed_field_profile}")
        freeze_gate_changed_bucket_transition_summary_map = (
            resolve_branch_selector_compatibility_target_contract_changed_bucket_transition_summary_map(
                stored_summary_map=compatibility_target_freeze_gate.get(
                    "changed_bucket_transition_summary_map"
                ),
                changed_bucket_details=freeze_gate_changed_bucket_details,
                bucket_keys=freeze_gate_changed_bucket_keys,
            )
        )
        freeze_gate_changed_bucket_transition_summaries = (
            resolve_branch_selector_compatibility_target_contract_changed_bucket_transition_summaries(
                stored_summaries=compatibility_target_freeze_gate.get(
                    "changed_bucket_transition_summaries"
                ),
                changed_bucket_details=freeze_gate_changed_bucket_details,
                changed_bucket_transition_summary_map=freeze_gate_changed_bucket_transition_summary_map,
                bucket_keys=freeze_gate_changed_bucket_keys,
            )
        )
        freeze_gate_change_review_summary = (
            resolve_branch_selector_compatibility_target_contract_change_review_summary(
                stored_summary=compatibility_target_freeze_gate.get("change_review_summary"),
                changed_field_profile=freeze_gate_changed_field_profile,
                changed_field_counts=freeze_gate_changed_field_counts,
                changed_bucket_transition_summaries=freeze_gate_changed_bucket_transition_summaries,
            )
        )
        if freeze_gate_change_review_summary != "<none>":
            lines.append(f"- change review summary: {freeze_gate_change_review_summary}")
        if freeze_gate_changed_bucket_transition_summaries:
            lines.append(
                "- changed bucket transitions: "
                f"{render_surface_list(freeze_gate_changed_bucket_transition_summaries)}"
            )
        freeze_gate_exact_changed_bucket_lines = (
            resolve_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
                stored_lines=freeze_gate_stored_exact_changed_bucket_lines,
                changed_bucket_transition_summary_map=freeze_gate_changed_bucket_transition_summary_map,
                bucket_keys=freeze_gate_changed_bucket_keys,
            )
        )
        if freeze_gate_exact_changed_bucket_lines:
            lines.append(
                "- exact changed bucket lines: "
                f"{render_surface_list(freeze_gate_exact_changed_bucket_lines)}"
            )
        freeze_gate_focus_changed_bucket_transition_lines = (
            resolve_branch_selector_compatibility_target_contract_exact_changed_bucket_lines(
                stored_lines=compatibility_target_freeze_gate.get(
                    "focus_changed_bucket_transition_lines"
                ),
                changed_bucket_transition_summary_map=freeze_gate_changed_bucket_transition_summary_map,
                bucket_keys=COMPATIBILITY_TARGET_CONTINUITY_FOCUS_BUCKET_KEYS,
            )
        )
        if freeze_gate_focus_changed_bucket_transition_lines:
            lines.append(
                "- focus continuity lines: "
                f"{render_surface_list(freeze_gate_focus_changed_bucket_transition_lines)}"
            )
        freeze_gate_focus_change_review_summary = (
            resolve_branch_selector_compatibility_target_contract_focus_change_review_summary(
                stored_summary=compatibility_target_freeze_gate.get("focus_change_review_summary"),
                changed_field_profile=freeze_gate_changed_field_profile,
                changed_field_counts=freeze_gate_changed_field_counts,
                focus_changed_bucket_transition_lines=freeze_gate_focus_changed_bucket_transition_lines,
                exact_changed_bucket_lines=freeze_gate_exact_changed_bucket_lines,
            )
        )
        if freeze_gate_focus_change_review_summary != "<none>":
            lines.append(
                f"- focus change review summary: {freeze_gate_focus_change_review_summary}"
            )
        for detail in freeze_gate_changed_bucket_details:
            changed_field_labels = str(detail.get("changed_field_labels") or "<none>")
            changed_field_transitions = [
                str(transition)
                for transition in (detail.get("changed_field_transitions") or [])
                if str(transition)
            ]
            changed_field_suffix = ""
            if changed_field_labels != "<none>":
                changed_field_suffix = f" (changed: {changed_field_labels})"
            if changed_field_transitions:
                changed_field_suffix = (
                    f"{changed_field_suffix[:-1]}; values: {'; '.join(changed_field_transitions)})"
                    if changed_field_suffix
                    else f" (values: {'; '.join(changed_field_transitions)})"
                )
            previous_rendered_state = render_branch_selector_compatibility_target_contract_state(
                detail.get("previous_state_label", "<none>"),
                context_bucket_label=detail.get("previous_context_bucket_label"),
                context_state_label=detail.get("previous_context_state_label"),
            )
            current_rendered_state = render_branch_selector_compatibility_target_contract_state(
                detail.get("current_state_label", "<none>"),
                context_bucket_label=detail.get("current_context_bucket_label"),
                context_state_label=detail.get("current_context_state_label"),
            )
            lines.append(
                "  - "
                f"{detail.get('bucket_label', detail.get('bucket_key', '<none>'))}: "
                f"{previous_rendered_state}"
                f"{render_contract_detail_suffix(detail.get('previous_candidate_status'), detail.get('previous_bundle_count'))}"
                " -> "
                f"{current_rendered_state}"
                f"{render_contract_detail_suffix(detail.get('current_candidate_status'), detail.get('current_bundle_count'))}"
                f"{changed_field_suffix}"
            )
        freeze_gate_added_bucket_keys = compatibility_target_freeze_gate.get("added_bucket_keys") or []
        if freeze_gate_added_bucket_keys:
            lines.append(
                f"- added buckets: {render_surface_list(freeze_gate_added_bucket_keys)}"
            )
        freeze_gate_added_bucket_details = compatibility_target_freeze_gate.get("added_bucket_details") or []
        for detail in freeze_gate_added_bucket_details:
            current_rendered_state = render_branch_selector_compatibility_target_contract_state(
                detail.get("current_state_label", "<none>"),
                context_bucket_label=detail.get("current_context_bucket_label"),
                context_state_label=detail.get("current_context_state_label"),
            )
            lines.append(
                "  - "
                f"{detail.get('bucket_label', detail.get('bucket_key', '<none>'))}: "
                f"{current_rendered_state}"
                f"{render_contract_detail_suffix(detail.get('current_candidate_status'), detail.get('current_bundle_count'))}"
            )
        freeze_gate_removed_bucket_keys = compatibility_target_freeze_gate.get("removed_bucket_keys") or []
        if freeze_gate_removed_bucket_keys:
            lines.append(
                f"- removed buckets: {render_surface_list(freeze_gate_removed_bucket_keys)}"
            )
        freeze_gate_removed_bucket_details = compatibility_target_freeze_gate.get("removed_bucket_details") or []
        for detail in freeze_gate_removed_bucket_details:
            previous_rendered_state = render_branch_selector_compatibility_target_contract_state(
                detail.get("previous_state_label", "<none>"),
                context_bucket_label=detail.get("previous_context_bucket_label"),
                context_state_label=detail.get("previous_context_state_label"),
            )
            lines.append(
                "  - "
                f"{detail.get('bucket_label', detail.get('bucket_key', '<none>'))}: "
                f"{previous_rendered_state}"
                f"{render_contract_detail_suffix(detail.get('previous_candidate_status'), detail.get('previous_bundle_count'))}"
            )
        if compatibility_target_freeze_gate.get("previous_contract_key"):
            lines.append(
                f"- previous contract key: {compatibility_target_freeze_gate.get('previous_contract_key')}"
            )
        if compatibility_target_freeze_gate.get("current_contract_key"):
            lines.append(
                f"- current contract key: {compatibility_target_freeze_gate.get('current_contract_key')}"
            )
        if compatibility_target_freeze_gate.get("next_action"):
            lines.append(f"- next action: {compatibility_target_freeze_gate.get('next_action')}")

    freeze_vs_runtime_decision = resolve_freeze_vs_runtime_decision_render_fields(
        summary.get("freeze_vs_runtime_decision") or {}
    )
    if freeze_vs_runtime_decision:
        lines.append("freeze-vs-runtime decision:")
        lines.append(f"- status: {freeze_vs_runtime_decision.get('status', '<none>')}")
        if freeze_vs_runtime_decision.get("summary"):
            lines.append(f"- summary: {freeze_vs_runtime_decision.get('summary')}")
        lines.append(
            "- runtime retarget: "
            f"{freeze_vs_runtime_decision.get('runtime_retarget_status', '<none>')} "
            f"(allow={'yes' if freeze_vs_runtime_decision.get('allow_runtime_retarget') else 'no'})"
        )
        lines.append(
            "- freeze gate: "
            f"{freeze_vs_runtime_decision.get('freeze_gate_status', '<none>')} "
            f"(allow={'yes' if freeze_vs_runtime_decision.get('allow_freeze') else 'no'})"
        )
        if freeze_vs_runtime_decision.get("contract_status"):
            lines.append(
                f"- contract status: {freeze_vs_runtime_decision.get('contract_status')}"
            )
        if freeze_vs_runtime_decision.get("previous_contract_key"):
            lines.append(
                f"- previous contract key: {freeze_vs_runtime_decision.get('previous_contract_key')}"
            )
        if freeze_vs_runtime_decision.get("current_contract_key"):
            lines.append(
                f"- current contract key: {freeze_vs_runtime_decision.get('current_contract_key')}"
            )
        family_classification = str(
            freeze_vs_runtime_decision.get("family_classification") or "<none>"
        )
        if family_classification != "<none>":
            lines.append(f"- family classification: {family_classification}")
        blocking_bucket_labels = freeze_vs_runtime_decision.get("blocking_bucket_labels") or []
        if blocking_bucket_labels:
            lines.append(
                f"- runtime blocking buckets: {', '.join(str(label) for label in blocking_bucket_labels)}"
            )
        blocking_bucket_keys = freeze_vs_runtime_decision.get("blocking_bucket_keys") or []
        if blocking_bucket_keys:
            lines.append(
                f"- runtime blocking bucket keys: {', '.join(str(bucket_key) for bucket_key in blocking_bucket_keys)}"
            )
        blocking_bucket_review_lines = (
            freeze_vs_runtime_decision.get("blocking_bucket_review_lines") or []
        )
        if blocking_bucket_review_lines:
            lines.append(
                "- runtime blocking review lines: "
                f"{render_surface_list([str(line) for line in blocking_bucket_review_lines])}"
            )
        open_bucket_count = int(freeze_vs_runtime_decision.get("open_bucket_count") or 0)
        ready_bucket_count = int(freeze_vs_runtime_decision.get("ready_bucket_count") or 0)
        if open_bucket_count > 0:
            lines.append(
                f"- narrowed target bucket coverage: {ready_bucket_count}/{open_bucket_count} open buckets ready"
            )
        candidate_bucket_labels = freeze_vs_runtime_decision.get("candidate_bucket_labels") or []
        if candidate_bucket_labels:
            lines.append(
                f"- freeze-ready buckets: {', '.join(str(label) for label in candidate_bucket_labels)}"
            )
        unresolved_bucket_labels = freeze_vs_runtime_decision.get("unresolved_bucket_labels") or []
        if unresolved_bucket_labels:
            lines.append(
                f"- still-unresolved buckets: {', '.join(str(label) for label in unresolved_bucket_labels)}"
            )
        required_condition = str(freeze_vs_runtime_decision.get("required_condition") or "<none>")
        if required_condition != "<none>":
            lines.append(f"- runtime rule: {required_condition}")
        continuity_status = str(freeze_vs_runtime_decision.get("continuity_status") or "<none>")
        if continuity_status != "<none>":
            lines.append(f"- continuity status: {continuity_status}")
        continuity_reason = str(freeze_vs_runtime_decision.get("continuity_reason") or "<none>")
        if continuity_reason != "<none>":
            lines.append(f"- continuity reason: {continuity_reason}")
        decision_context_sensitive_bucket_keys = (
            freeze_vs_runtime_decision.get("context_sensitive_bucket_keys") or []
        )
        if decision_context_sensitive_bucket_keys:
            lines.append(
                "- context-sensitive buckets: "
                f"{', '.join(str(bucket_key) for bucket_key in decision_context_sensitive_bucket_keys)}"
            )
            lines.append(
                "- branch-context completeness: "
                f"previous={'yes' if freeze_vs_runtime_decision.get('previous_context_metadata_complete') else 'no'}, "
                f"current={'yes' if freeze_vs_runtime_decision.get('current_context_metadata_complete') else 'no'}"
            )
        decision_previous_missing_context_metadata_bucket_keys = (
            freeze_vs_runtime_decision.get("previous_missing_context_metadata_bucket_keys")
            or []
        )
        if decision_previous_missing_context_metadata_bucket_keys:
            lines.append(
                "- previous missing context buckets: "
                f"{', '.join(str(bucket_key) for bucket_key in decision_previous_missing_context_metadata_bucket_keys)}"
            )
        decision_current_missing_context_metadata_bucket_keys = (
            freeze_vs_runtime_decision.get("current_missing_context_metadata_bucket_keys")
            or []
        )
        if decision_current_missing_context_metadata_bucket_keys:
            lines.append(
                "- current missing context buckets: "
                f"{', '.join(str(bucket_key) for bucket_key in decision_current_missing_context_metadata_bucket_keys)}"
            )
        decision_missing_context_metadata_bucket_keys = (
            freeze_vs_runtime_decision.get("missing_context_metadata_bucket_keys") or []
        )
        if decision_missing_context_metadata_bucket_keys:
            lines.append(
                "- missing context metadata buckets: "
                f"{', '.join(str(bucket_key) for bucket_key in decision_missing_context_metadata_bucket_keys)}"
            )
        current_state_map_source = str(
            freeze_vs_runtime_decision.get("current_state_map_source") or "<none>"
        )
        previous_state_map_source = str(
            freeze_vs_runtime_decision.get("previous_state_map_source") or "<none>"
        )
        if current_state_map_source != "<none>" or previous_state_map_source != "<none>":
            lines.append(
                "- state map availability: "
                f"previous={'yes' if freeze_vs_runtime_decision.get('previous_state_map_available') else 'no'}, "
                f"current={'yes' if freeze_vs_runtime_decision.get('current_state_map_available') else 'no'}"
            )
            lines.append(
                "- state map sources: "
                f"previous={previous_state_map_source}, current={current_state_map_source}"
            )
        contract_change_signal = str(
            freeze_vs_runtime_decision.get("contract_change_signal") or "<none>"
        )
        if contract_change_signal != "<none>":
            lines.append(f"- contract change signal: {contract_change_signal}")
        changed_bucket_keys = freeze_vs_runtime_decision.get("changed_bucket_keys") or []
        if changed_bucket_keys:
            lines.append(
                f"- changed buckets: {', '.join(str(bucket_key) for bucket_key in changed_bucket_keys)}"
            )
        changed_runtime_overlap_status = str(
            freeze_vs_runtime_decision.get("changed_runtime_overlap_status") or "<none>"
        )
        changed_runtime_overlap_summary = str(
            freeze_vs_runtime_decision.get("changed_runtime_overlap_summary") or ""
        )
        if changed_runtime_overlap_status != "<none>":
            lines.append(f"- changed/runtime relation: {changed_runtime_overlap_status}")
        if changed_runtime_overlap_summary:
            lines.append(f"- changed/runtime summary: {changed_runtime_overlap_summary}")
        runtime_blocking_changed_bucket_labels = (
            freeze_vs_runtime_decision.get("runtime_blocking_changed_bucket_labels") or []
        )
        if runtime_blocking_changed_bucket_labels:
            lines.append(
                "- changed buckets still blocking runtime retarget: "
                f"{', '.join(str(label) for label in runtime_blocking_changed_bucket_labels)}"
            )
        runtime_blocking_changed_bucket_keys = (
            freeze_vs_runtime_decision.get("runtime_blocking_changed_bucket_keys") or []
        )
        if runtime_blocking_changed_bucket_keys:
            lines.append(
                "- changed/runtime-blocking bucket keys: "
                f"{', '.join(str(bucket_key) for bucket_key in runtime_blocking_changed_bucket_keys)}"
            )
        runtime_blocking_changed_bucket_review_lines = (
            freeze_vs_runtime_decision.get("runtime_blocking_changed_bucket_review_lines") or []
        )
        if runtime_blocking_changed_bucket_review_lines:
            lines.append(
                "- shared changed/runtime review lines: "
                f"{render_surface_list([str(line) for line in runtime_blocking_changed_bucket_review_lines])}"
            )
        freeze_only_changed_bucket_keys = (
            freeze_vs_runtime_decision.get("freeze_only_changed_bucket_keys") or []
        )
        if not freeze_only_changed_bucket_keys and changed_bucket_keys:
            freeze_only_changed_bucket_keys = summarize_compatibility_target_bucket_key_difference(
                changed_bucket_keys,
                runtime_blocking_changed_bucket_keys,
            )
        freeze_only_changed_bucket_labels = (
            freeze_vs_runtime_decision.get("freeze_only_changed_bucket_labels") or []
        )
        if not freeze_only_changed_bucket_labels and freeze_only_changed_bucket_keys:
            freeze_only_changed_bucket_labels = [
                compatibility_target_bucket_label(str(bucket_key))
                for bucket_key in freeze_only_changed_bucket_keys
            ]
        if freeze_only_changed_bucket_labels:
            lines.append(
                "- changed buckets outside runtime blockers: "
                f"{', '.join(str(label) for label in freeze_only_changed_bucket_labels)}"
            )
        if freeze_only_changed_bucket_keys:
            lines.append(
                "- freeze-only changed bucket keys: "
                f"{', '.join(str(bucket_key) for bucket_key in freeze_only_changed_bucket_keys)}"
            )
        runtime_only_blocking_bucket_keys = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_bucket_keys") or []
        )
        if not runtime_only_blocking_bucket_keys and blocking_bucket_keys:
            runtime_only_blocking_bucket_keys = summarize_compatibility_target_bucket_key_difference(
                blocking_bucket_keys,
                runtime_blocking_changed_bucket_keys,
            )
        runtime_only_blocking_bucket_labels = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_bucket_labels") or []
        )
        if not runtime_only_blocking_bucket_labels and runtime_only_blocking_bucket_keys:
            runtime_only_blocking_bucket_labels = [
                compatibility_target_bucket_label(str(bucket_key))
                for bucket_key in runtime_only_blocking_bucket_keys
            ]
        if runtime_only_blocking_bucket_labels:
            lines.append(
                "- runtime blockers outside narrowed drift: "
                f"{', '.join(str(label) for label in runtime_only_blocking_bucket_labels)}"
            )
        if runtime_only_blocking_bucket_keys:
            lines.append(
                "- runtime-only blocking bucket keys: "
                f"{', '.join(str(bucket_key) for bucket_key in runtime_only_blocking_bucket_keys)}"
            )
        runtime_only_blocking_bucket_review_lines = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_bucket_review_lines") or []
        )
        if runtime_only_blocking_bucket_review_lines:
            lines.append(
                "- runtime-only blocker review lines: "
                f"{render_surface_list([str(line) for line in runtime_only_blocking_bucket_review_lines])}"
            )
        runtime_only_blocking_narrowing_status = str(
            freeze_vs_runtime_decision.get("runtime_only_blocking_narrowing_status") or "<none>"
        )
        runtime_only_blocking_narrowing_summary = str(
            freeze_vs_runtime_decision.get("runtime_only_blocking_narrowing_summary") or ""
        )
        if runtime_only_blocking_narrowing_status != "<none>":
            lines.append(
                f"- runtime-only blocker narrowing status: {runtime_only_blocking_narrowing_status}"
            )
        if runtime_only_blocking_narrowing_summary:
            lines.append(
                f"- runtime-only blocker narrowing summary: {runtime_only_blocking_narrowing_summary}"
            )
        runtime_only_blocking_candidate_coverage_status = str(
            freeze_vs_runtime_decision.get("runtime_only_blocking_candidate_coverage_status")
            or "<none>"
        )
        runtime_only_blocking_candidate_coverage_summary = str(
            freeze_vs_runtime_decision.get("runtime_only_blocking_candidate_coverage_summary")
            or ""
        )
        if runtime_only_blocking_candidate_coverage_status != "<none>":
            lines.append(
                "- runtime-only candidate coverage status: "
                f"{runtime_only_blocking_candidate_coverage_status}"
            )
        if runtime_only_blocking_candidate_coverage_summary:
            lines.append(
                "- runtime-only candidate coverage summary: "
                f"{runtime_only_blocking_candidate_coverage_summary}"
            )
        runtime_only_blocking_ready_bucket_labels = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_ready_bucket_labels") or []
        )
        if runtime_only_blocking_ready_bucket_labels:
            lines.append(
                "- runtime-only blockers already represented in narrowed target: "
                f"{', '.join(str(label) for label in runtime_only_blocking_ready_bucket_labels)}"
            )
        runtime_only_blocking_ready_bucket_keys = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_ready_bucket_keys") or []
        )
        if runtime_only_blocking_ready_bucket_keys:
            lines.append(
                "- runtime-only ready bucket keys: "
                f"{', '.join(str(bucket_key) for bucket_key in runtime_only_blocking_ready_bucket_keys)}"
            )
        runtime_only_blocking_ready_bucket_review_lines = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_ready_bucket_review_lines") or []
        )
        if runtime_only_blocking_ready_bucket_review_lines:
            lines.append(
                "- runtime-only ready bucket review lines: "
                f"{render_surface_list([str(line) for line in runtime_only_blocking_ready_bucket_review_lines])}"
            )
        runtime_only_blocking_ready_bucket_next_actions = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_ready_bucket_next_actions") or []
        )
        if runtime_only_blocking_ready_bucket_next_actions:
            lines.append(
                "- runtime-only ready bucket next actions: "
                f"{render_surface_list([str(line) for line in runtime_only_blocking_ready_bucket_next_actions])}"
            )
        runtime_only_blocking_unresolved_bucket_labels = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_unresolved_bucket_labels") or []
        )
        if runtime_only_blocking_unresolved_bucket_labels:
            lines.append(
                "- runtime-only blockers still unresolved in narrowing: "
                f"{', '.join(str(label) for label in runtime_only_blocking_unresolved_bucket_labels)}"
            )
        runtime_only_blocking_unresolved_bucket_keys = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_unresolved_bucket_keys") or []
        )
        if runtime_only_blocking_unresolved_bucket_keys:
            lines.append(
                "- runtime-only unresolved bucket keys: "
                f"{', '.join(str(bucket_key) for bucket_key in runtime_only_blocking_unresolved_bucket_keys)}"
            )
        runtime_only_blocking_unresolved_bucket_review_lines = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_unresolved_bucket_review_lines") or []
        )
        if runtime_only_blocking_unresolved_bucket_review_lines:
            lines.append(
                "- runtime-only unresolved bucket review lines: "
                f"{render_surface_list([str(line) for line in runtime_only_blocking_unresolved_bucket_review_lines])}"
            )
        runtime_only_blocking_unresolved_bucket_next_actions = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_unresolved_bucket_next_actions") or []
        )
        if runtime_only_blocking_unresolved_bucket_next_actions:
            lines.append(
                "- runtime-only unresolved bucket next actions: "
                f"{render_surface_list([str(line) for line in runtime_only_blocking_unresolved_bucket_next_actions])}"
            )
        runtime_only_blocking_missing_candidate_bucket_labels = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_missing_candidate_bucket_labels") or []
        )
        if runtime_only_blocking_missing_candidate_bucket_labels:
            lines.append(
                "- runtime-only blockers missing narrowed-candidate coverage: "
                f"{', '.join(str(label) for label in runtime_only_blocking_missing_candidate_bucket_labels)}"
            )
        runtime_only_blocking_missing_candidate_bucket_keys = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_missing_candidate_bucket_keys")
            or []
        )
        if runtime_only_blocking_missing_candidate_bucket_keys:
            lines.append(
                "- runtime-only missing-candidate bucket keys: "
                f"{', '.join(str(bucket_key) for bucket_key in runtime_only_blocking_missing_candidate_bucket_keys)}"
            )
        runtime_only_blocking_missing_candidate_bucket_review_lines = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_missing_candidate_bucket_review_lines")
            or []
        )
        if runtime_only_blocking_missing_candidate_bucket_review_lines:
            lines.append(
                "- runtime-only missing-candidate bucket review lines: "
                f"{render_surface_list([str(line) for line in runtime_only_blocking_missing_candidate_bucket_review_lines])}"
            )
        runtime_only_blocking_bucket_coverage_lines = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_bucket_coverage_lines") or []
        )
        if runtime_only_blocking_bucket_coverage_lines:
            lines.append(
                "- runtime-only candidate coverage lines: "
                f"{render_surface_list([str(line) for line in runtime_only_blocking_bucket_coverage_lines])}"
            )
        runtime_only_blocking_missing_candidate_bucket_next_actions = (
            freeze_vs_runtime_decision.get("runtime_only_blocking_missing_candidate_bucket_next_actions")
            or []
        )
        if runtime_only_blocking_missing_candidate_bucket_next_actions:
            lines.append(
                "- runtime-only missing-candidate next actions: "
                f"{render_surface_list([str(line) for line in runtime_only_blocking_missing_candidate_bucket_next_actions])}"
            )
        runtime_only_blocking_next_action = str(
            freeze_vs_runtime_decision.get("runtime_only_blocking_next_action") or ""
        )
        if runtime_only_blocking_next_action:
            lines.append(
                f"- runtime-only blocker next action: {runtime_only_blocking_next_action}"
            )
        changed_bucket_count = int(freeze_vs_runtime_decision.get("changed_bucket_count") or 0)
        runtime_blocking_changed_bucket_count = int(
            freeze_vs_runtime_decision.get("runtime_blocking_changed_bucket_count") or 0
        )
        freeze_only_changed_bucket_count = int(
            freeze_vs_runtime_decision.get("freeze_only_changed_bucket_count") or 0
        )
        runtime_only_blocking_bucket_count = int(
            freeze_vs_runtime_decision.get("runtime_only_blocking_bucket_count") or 0
        )
        runtime_only_blocking_ready_bucket_count = int(
            freeze_vs_runtime_decision.get("runtime_only_blocking_ready_bucket_count") or 0
        )
        runtime_only_blocking_unresolved_bucket_count = int(
            freeze_vs_runtime_decision.get("runtime_only_blocking_unresolved_bucket_count") or 0
        )
        runtime_only_blocking_missing_candidate_bucket_count = int(
            freeze_vs_runtime_decision.get("runtime_only_blocking_missing_candidate_bucket_count") or 0
        )
        if (
            changed_bucket_count > 0
            or runtime_blocking_changed_bucket_count > 0
            or freeze_only_changed_bucket_count > 0
            or runtime_only_blocking_bucket_count > 0
        ):
            lines.append(
                "- changed/runtime counts: "
                f"changed={changed_bucket_count}, "
                f"shared={runtime_blocking_changed_bucket_count}, "
                f"freeze-only={freeze_only_changed_bucket_count}, "
                f"runtime-only={runtime_only_blocking_bucket_count}"
            )
        if (
            runtime_only_blocking_ready_bucket_count
            or runtime_only_blocking_unresolved_bucket_count
            or runtime_only_blocking_missing_candidate_bucket_count
        ):
            lines.append(
                "- runtime-only narrowing counts: "
                f"ready={runtime_only_blocking_ready_bucket_count}, "
                f"unresolved={runtime_only_blocking_unresolved_bucket_count}, "
                f"missing-candidate={runtime_only_blocking_missing_candidate_bucket_count}"
            )
        metadata_only_changed_bucket_keys = (
            freeze_vs_runtime_decision.get("metadata_only_changed_bucket_keys") or []
        )
        if metadata_only_changed_bucket_keys:
            lines.append(
                "- metadata-only changed buckets: "
                f"{', '.join(str(bucket_key) for bucket_key in metadata_only_changed_bucket_keys)}"
            )
        representative_state_changed_bucket_keys = (
            freeze_vs_runtime_decision.get("representative_state_changed_bucket_keys") or []
        )
        if representative_state_changed_bucket_keys:
            lines.append(
                "- representative-state changed buckets: "
                f"{', '.join(str(bucket_key) for bucket_key in representative_state_changed_bucket_keys)}"
            )
        changed_field_counts = freeze_vs_runtime_decision.get("changed_field_counts") or {}
        if changed_field_counts:
            lines.append(
                "- changed field counts: "
                f"{render_branch_selector_compatibility_target_contract_changed_field_counts(changed_field_counts)}"
            )
        changed_field_profile = str(
            freeze_vs_runtime_decision.get("changed_field_profile") or "<none>"
        )
        if changed_field_profile != "<none>":
            lines.append(f"- changed field profile: {changed_field_profile}")
        change_review_summary = str(
            freeze_vs_runtime_decision.get("change_review_summary") or ""
        )
        if change_review_summary:
            lines.append(f"- change review summary: {change_review_summary}")
        changed_bucket_transition_summaries = (
            freeze_vs_runtime_decision.get("changed_bucket_transition_summaries") or []
        )
        if changed_bucket_transition_summaries:
            lines.append(
                "- changed bucket transitions: "
                f"{render_surface_list(changed_bucket_transition_summaries)}"
            )
        exact_changed_bucket_lines = freeze_vs_runtime_decision.get("exact_changed_bucket_lines") or []
        if exact_changed_bucket_lines:
            lines.append(
                "- exact changed bucket lines: "
                f"{render_surface_list(exact_changed_bucket_lines)}"
            )
        focus_changed_bucket_transition_lines = (
            freeze_vs_runtime_decision.get("focus_changed_bucket_transition_lines") or []
        )
        if focus_changed_bucket_transition_lines:
            lines.append(
                "- focus continuity lines: "
                f"{render_surface_list(focus_changed_bucket_transition_lines)}"
            )
        change_classification_source = str(
            freeze_vs_runtime_decision.get("change_classification_source") or "<none>"
        )
        change_classification_detail_complete = bool(
            freeze_vs_runtime_decision.get("change_classification_detail_complete")
        )
        if change_classification_source != "<none>" or changed_bucket_keys:
            lines.append(
                "- change classification source: "
                f"{change_classification_source} "
                f"(detail-complete={'yes' if change_classification_detail_complete else 'no'})"
            )
        focus_change_review_summary = str(
            freeze_vs_runtime_decision.get("focus_change_review_summary") or ""
        )
        if focus_change_review_summary:
            lines.append(
                f"- focus change review summary: {focus_change_review_summary}"
            )
        if freeze_vs_runtime_decision.get("review_as_fresh_contract"):
            lines.append(
                "- review posture: treat the narrowed target as a fresh contract before freezing it"
            )
        if freeze_vs_runtime_decision.get("next_action"):
            lines.append(f"- next action: {freeze_vs_runtime_decision.get('next_action')}")

    seam_buckets = summary.get("seam_buckets") or []
    if seam_buckets:
        lines.append("seam buckets:")
        for bucket in seam_buckets:
            line = f"- {bucket.get('label', '<none>')}: {bucket.get('status', '<none>')}"
            evidence = bucket.get("evidence") or []
            if evidence:
                line += f" ({'; '.join(evidence)})"
            lines.append(line)

    query_two_alignment = summary.get("query_two_alignment") or {}
    if query_two_alignment:
        lines.append("query #2 internal alignment:")
        for state in query_two_alignment.get("states") or []:
            line = f"- {state.get('state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}]"
            maintained_family_states = state.get("maintained_query_two_family_states") or []
            if maintained_family_states:
                rendered_maintained_family_states = "; ".join(
                    f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                    for family_state in maintained_family_states
                )
                line += f" -> maintained query-#2 families: {rendered_maintained_family_states}"
            if state.get("shared_non_exact_maintained_query_two_family_across_query_two_fanout_present"):
                line += " (shared best maintained family across query-#2 fanout)"
            elif state.get("shared_maintained_query_two_family_across_query_two_fanout_present"):
                line += " (shared maintained family across query-#2 fanout)"
            lines.append(line)

    smart_query_default_alignment = summary.get("smart_query_default_alignment") or {}
    if smart_query_default_alignment:
        lines.append("smart-query/default-order alignment:")
        for state in smart_query_default_alignment.get("states") or []:
            default_order_states = state.get("default_order_states") or []
            reset_order_states = state.get("reset_order_states") or []
            runtime_env_states = state.get("runtime_env_states") or []
            query_document_source_states = state.get("query_document_source_states") or []
            query_two_states = state.get("query_two_states") or []
            rendered_default_order_states = "; ".join(
                f"{order_state.get('state_label', '<none>')} [{', '.join(order_state.get('bundle_labels') or ['<none>'])}]"
                for order_state in default_order_states
            ) or "<none>"
            rendered_reset_order_states = "; ".join(
                f"{order_state.get('state_label', '<none>')} [{', '.join(order_state.get('bundle_labels') or ['<none>'])}]"
                for order_state in reset_order_states
            ) or "<none>"
            maintained_reset_order_states = state.get("maintained_reset_order_states") or []
            rendered_maintained_reset_order_states = "; ".join(
                f"{maintained_reset_order_state.get('state_label', '<none>')} [{', '.join(maintained_reset_order_state.get('bundle_labels') or ['<none>'])}]"
                for maintained_reset_order_state in maintained_reset_order_states
            ) or "<none>"
            rendered_runtime_env_states = "; ".join(
                f"{runtime_env_state.get('state_label', '<none>')} [{', '.join(runtime_env_state.get('bundle_labels') or ['<none>'])}]"
                for runtime_env_state in runtime_env_states
            ) or "<none>"
            rendered_query_document_source_states = "; ".join(
                f"{query_document_source_state.get('state_label', '<none>')} [{', '.join(query_document_source_state.get('bundle_labels') or ['<none>'])}]"
                for query_document_source_state in query_document_source_states
            ) or "<none>"
            rendered_query_two_states = "; ".join(
                f"{query_two_state.get('state_label', '<none>')} [{', '.join(query_two_state.get('bundle_labels') or ['<none>'])}]"
                for query_two_state in query_two_states
            ) or "<none>"
            line = (
                f"- {state.get('smart_query_alignment_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] -> qmd default: {rendered_default_order_states}"
            )
            maintained_default_order_states = state.get("maintained_default_order_states") or []
            if maintained_default_order_states:
                rendered_maintained_default_order_states = "; ".join(
                    f"{maintained_default_order_state.get('state_label', '<none>')} [{', '.join(maintained_default_order_state.get('bundle_labels') or ['<none>'])}]"
                    for maintained_default_order_state in maintained_default_order_states
                )
                line += f" | maintained qmd order: {rendered_maintained_default_order_states}"
            if state.get("has_non_missing_query_document_source_state"):
                line += f" | query-document source: {rendered_query_document_source_states}"
            line += f" | query-#2: {rendered_query_two_states}"
            if state.get("has_non_missing_reset_order_state"):
                line += f" | cache-reset order: {rendered_reset_order_states}"
            if state.get("has_maintained_reset_order_annotations"):
                line += f" | maintained cache-reset order: {rendered_maintained_reset_order_states}"
            if state.get("has_non_missing_runtime_env_state"):
                line += f" | runtime-env focus: {rendered_runtime_env_states}"
            maintained_family_states = state.get("maintained_query_two_family_states") or []
            if maintained_family_states:
                rendered_maintained_family_states = "; ".join(
                    f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                    for family_state in maintained_family_states
                )
                line += f" -> maintained query-#2 families: {rendered_maintained_family_states}"
            annotations: list[str] = []
            if state.get(
                "exact_smart_query_alignment_query_two_fanout_without_exact_maintained_default_order_state_present"
            ):
                annotations.append("still lacks exact maintained qmd-order overlap across query-#2 fanout")
            if state.get(
                "exact_smart_query_alignment_query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_without_exact_maintained_reset_order_state_present"
            ):
                annotations.append(
                    "still lacks exact maintained cache-reset-order overlap across query-#2 fanout"
                )
            elif state.get(
                "exact_smart_query_default_and_replay_alignment_with_reset_snapback_without_exact_maintained_reset_order_state_present"
            ):
                annotations.append(
                    "locally green reset-snapback row still lacks exact maintained cache-reset-order overlap"
                )
            if state.get("shared_query_document_source_across_query_two_fanout_present"):
                annotations.append("shared replay/query-document source across query-#2 fanout")
            if state.get("query_two_fanout_with_stable_reset_order_present"):
                annotations.append("stable raw cache-reset order across query-#2 fanout")
            if state.get(
                "non_exact_smart_query_alignment_with_reset_snapback_and_without_exact_smart_query_replay_alignment_present"
            ):
                annotations.append(
                    "qmd-after-reset still snaps back to smart-query default on this diverging row"
                )
            if state.get(
                "non_exact_smart_query_alignment_with_exact_smart_query_replay_alignment_present"
            ):
                annotations.append(
                    "exact smart-query/qmd-replay overlap on this diverging row"
                )
                if smart_query_default_alignment.get(
                    "shared_exact_smart_query_default_alignment_with_separate_non_exact_smart_query_replay_alignment_present"
                ):
                    annotations.append(
                        "exact smart-query/qmd-default overlap only appears on a different checked row"
                    )
            if state.get("query_two_fanout_with_reset_order_matching_smart_query_default_order_present"):
                annotations.append("exact smart-query/qmd-after-reset overlap across query-#2 fanout")
                if smart_query_default_alignment.get(
                    "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_replay_and_reset_order_matching_smart_query_default_order_present"
                ) and not state.get(
                    "query_two_fanout_with_replay_order_matching_smart_query_default_order_present"
                ):
                    annotations.append(
                        "exact smart-query/qmd-replay overlap only appears on a different checked row"
                    )
            if state.get(
                "query_two_fanout_with_replay_order_matching_smart_query_default_order_present"
            ) and not state.get(
                "query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present"
            ):
                annotations.append("exact smart-query/qmd-replay overlap across query-#2 fanout")
                if smart_query_default_alignment.get(
                    "shared_smart_query_alignment_exact_match_query_two_fanout_with_separate_reset_order_matching_smart_query_default_order_present"
                ) and not state.get(
                    "query_two_fanout_with_reset_order_matching_smart_query_default_order_present"
                ):
                    annotations.append(
                        "exact smart-query/qmd-after-reset overlap only appears on a different checked row"
                    )
            if state.get("exact_match_present") and smart_query_default_alignment.get(
                "shared_exact_smart_query_default_alignment_with_separate_non_exact_smart_query_replay_alignment_present"
            ) and not state.get(
                "query_two_fanout_with_exact_smart_query_replay_alignment_present"
            ):
                annotations.append(
                    "exact smart-query/qmd-replay overlap only appears on a different checked row"
                )
            if state.get(
                "query_two_fanout_with_overlapping_replay_and_reset_order_matching_smart_query_default_order_present"
            ):
                annotations.append(
                    "contains locally triple-aligned smart-query/qmd-default/qmd-replay/qmd-after-reset bundle"
                )
            elif state.get("exact_match_present") and state.get(
                "query_two_fanout_with_exact_smart_query_replay_alignment_present"
            ) and not state.get(
                "query_two_fanout_with_replay_order_matching_smart_query_default_order_present"
            ):
                annotations.append(
                    "contains locally dual-aligned smart-query/qmd-default + smart-query-replay/qmd-replay bundle"
                )
            if state.get("query_two_fanout_with_stable_runtime_env_state_present"):
                annotations.append("stable runtime-env focus across query-#2 fanout")
            if state.get("shared_non_exact_maintained_query_two_family_across_query_two_fanout_present"):
                annotations.append("shared best maintained family across query-#2 fanout")
            elif state.get("shared_exact_maintained_query_two_family_across_query_two_fanout_present"):
                annotations.append("shared exact maintained family across query-#2 fanout")
            elif state.get("shared_maintained_query_two_family_across_query_two_fanout_present"):
                annotations.append("shared maintained family across query-#2 fanout")
            if state.get(
                "shared_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_and_without_shared_exact_maintained_query_two_family_state_present"
            ):
                if state.get("exact_match_present"):
                    annotations.append(
                        "exact local green row still lacks stable raw cache-reset-order overlap and shared exact maintained-family overlap"
                    )
                else:
                    annotations.append(
                        "still lacks stable raw cache-reset-order overlap and shared exact maintained-family overlap"
                    )
            elif state.get(
                "shared_exact_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_present"
            ):
                annotations.append("still lacks stable raw cache-reset-order overlap")
            elif state.get(
                "shared_maintained_query_two_family_across_query_two_fanout_without_stable_reset_order_present"
            ):
                annotations.append("still lacks stable raw cache-reset-order overlap")
            if annotations:
                line += f" ({'; '.join(annotations)})"
            lines.append(line)

    default_order_query_two_correlation = summary.get("default_order_query_two_correlation") or {}
    if default_order_query_two_correlation:
        lines.append("default-order/query-#2 coupling:")
        for state in default_order_query_two_correlation.get("states") or []:
            query_two_states = state.get("query_two_states") or []
            rendered_query_two_states = "; ".join(
                f"{query_two_state.get('state_label', '<none>')} [{', '.join(query_two_state.get('bundle_labels') or ['<none>'])}]"
                for query_two_state in query_two_states
            ) or "<none>"
            line = (
                f"- {state.get('default_order_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] -> {rendered_query_two_states}"
            )
            maintained_family_states = state.get("maintained_query_two_family_states") or []
            if maintained_family_states:
                rendered_maintained_family_states = "; ".join(
                    f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                    for family_state in maintained_family_states
                )
                line += f" -> maintained query-#2 families: {rendered_maintained_family_states}"
            lines.append(line)

    replay_order_default_order_query_two_correlation = (
        summary.get("replay_order_default_order_query_two_correlation") or {}
    )
    if replay_order_default_order_query_two_correlation:
        lines.append("qmd-replay/default-order/query-#2 fanout:")
        for state in replay_order_default_order_query_two_correlation.get("states") or []:
            default_order_states = state.get("default_order_states") or []
            rendered_default_order_states_list: list[str] = []
            for default_order_state in default_order_states:
                query_two_states = default_order_state.get("query_two_states") or []
                rendered_query_two_states = "; ".join(
                    f"{query_two_state.get('state_label', '<none>')} [{', '.join(query_two_state.get('bundle_labels') or ['<none>'])}]"
                    for query_two_state in query_two_states
                ) or "<none>"
                rendered_default_order_state = (
                    f"{default_order_state.get('state_label', '<none>')} [{', '.join(default_order_state.get('bundle_labels') or ['<none>'])}] => {rendered_query_two_states}"
                )
                rendered_default_order_states_list.append(rendered_default_order_state)
            line = (
                f"- {state.get('replay_order_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] -> default/query-#2: {'; '.join(rendered_default_order_states_list) or '<none>'}"
            )
            maintained_family_states = state.get("maintained_query_two_family_states") or []
            if maintained_family_states:
                rendered_maintained_family_states = "; ".join(
                    f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                    for family_state in maintained_family_states
                )
                line += f" -> maintained query-#2 families: {rendered_maintained_family_states}"
            annotations: list[str] = []
            if state.get("default_order_query_two_fanout_present", False) and state.get(
                "has_maintained_query_two_family_identity_annotations", False
            ) and state.get("all_bundles_same_maintained_query_two_family_identity_state", False) and state.get(
                "non_exact_maintained_query_two_family_identity_state_present", False
            ):
                annotations.append(
                    "shared best maintained family across default/query-#2 fanout"
                )
            elif state.get(
                "default_order_query_two_fanout_with_shared_exact_maintained_query_two_family_state_present",
                False,
            ):
                annotations.append(
                    "shared exact maintained family across default/query-#2 fanout"
                )
            elif state.get("default_order_query_two_fanout_present", False) and state.get(
                "has_maintained_query_two_family_identity_annotations", False
            ) and state.get("all_bundles_same_maintained_query_two_family_identity_state", False):
                annotations.append(
                    "shared maintained family across default/query-#2 fanout"
                )
            if annotations:
                line += f" ({'; '.join(annotations)})"
            lines.append(line)

    default_order_query_two_reset_order_correlation = (
        summary.get("default_order_query_two_reset_order_correlation") or {}
    )
    if default_order_query_two_reset_order_correlation:
        lines.append("default-order/query-#2/reset-order fanout:")
        for state in default_order_query_two_reset_order_correlation.get("states") or []:
            query_two_states = state.get("query_two_states") or []
            rendered_query_two_states_list: list[str] = []
            for query_two_state in query_two_states:
                reset_order_states = query_two_state.get("reset_order_states") or []
                rendered_reset_order_states = "; ".join(
                    f"{reset_order_state.get('state_label', '<none>')} [{', '.join(reset_order_state.get('bundle_labels') or ['<none>'])}]"
                    for reset_order_state in reset_order_states
                ) or "<none>"
                rendered_query_two_state = (
                    f"{query_two_state.get('state_label', '<none>')} [{', '.join(query_two_state.get('bundle_labels') or ['<none>'])}] => cache-reset: {rendered_reset_order_states}"
                )
                maintained_family_states = query_two_state.get("maintained_query_two_family_states") or []
                if maintained_family_states:
                    rendered_maintained_family_states = "; ".join(
                        f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                        for family_state in maintained_family_states
                    )
                    rendered_query_two_state += (
                        f" -> maintained query-#2 families: {rendered_maintained_family_states}"
                    )
                rendered_query_two_states_list.append(rendered_query_two_state)
            coupling_label = (
                "one-to-one query-#2→cache-reset-order"
                if state.get("query_two_reset_order_coupled", False)
                else "mixed"
            )
            line = (
                f"- {state.get('default_order_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] (branch coupling: {coupling_label}) -> {'; '.join(rendered_query_two_states_list) or '<none>'}"
            )
            annotations: list[str] = []
            if state.get(
                "query_two_reset_order_fanout_with_shared_non_exact_maintained_query_two_family_state_present"
            ):
                annotations.append(
                    "shared best maintained family across query-#2/reset-order fanout"
                )
            elif state.get(
                "query_two_reset_order_fanout_with_shared_exact_maintained_query_two_family_state_present"
            ):
                annotations.append(
                    "shared exact maintained family across query-#2/reset-order fanout"
                )
            elif state.get(
                "query_two_reset_order_fanout_with_shared_maintained_query_two_family_state_present"
            ):
                annotations.append("shared maintained family across query-#2/reset-order fanout")
            if annotations:
                line += f" ({'; '.join(annotations)})"
            lines.append(line)

    reset_order_default_order_query_two_correlation = (
        summary.get("reset_order_default_order_query_two_correlation") or {}
    )
    if reset_order_default_order_query_two_correlation:
        lines.append("cache-reset-order/default-order/query-#2 fanout:")
        for state in reset_order_default_order_query_two_correlation.get("states") or []:
            default_order_states = state.get("default_order_states") or []
            rendered_default_order_states_list: list[str] = []
            for default_order_state in default_order_states:
                query_two_states = default_order_state.get("query_two_states") or []
                rendered_query_two_states_list: list[str] = []
                for query_two_state in query_two_states:
                    rendered_query_two_state = (
                        f"{query_two_state.get('state_label', '<none>')} [{', '.join(query_two_state.get('bundle_labels') or ['<none>'])}]"
                    )
                    cache_reset_query_two_states = (
                        query_two_state.get("cache_reset_query_two_states") or []
                    )
                    if query_two_state.get("has_non_missing_cache_reset_query_two_state") or query_two_state.get(
                        "cache_reset_query_two_fanout_present"
                    ):
                        rendered_cache_reset_query_two_states = "; ".join(
                            f"{cache_reset_query_two_state.get('state_label', '<none>')} [{', '.join(cache_reset_query_two_state.get('bundle_labels') or ['<none>'])}]"
                            for cache_reset_query_two_state in cache_reset_query_two_states
                        )
                        rendered_query_two_state += (
                            f" -> cache-reset query-#2: {rendered_cache_reset_query_two_states}"
                        )
                    maintained_family_states = query_two_state.get("maintained_query_two_family_states") or []
                    if maintained_family_states:
                        rendered_maintained_family_states = "; ".join(
                            f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                            for family_state in maintained_family_states
                        )
                        rendered_query_two_state += (
                            f" -> maintained query-#2 families: {rendered_maintained_family_states}"
                        )
                    rendered_query_two_states_list.append(rendered_query_two_state)
                rendered_default_order_state = (
                    f"{default_order_state.get('state_label', '<none>')} [{', '.join(default_order_state.get('bundle_labels') or ['<none>'])}] => {'; '.join(rendered_query_two_states_list) or '<none>'}"
                )
                rendered_default_order_states_list.append(rendered_default_order_state)
            lines.append(
                f"- {state.get('reset_order_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] -> default/query-#2: {'; '.join(rendered_default_order_states_list) or '<none>'}"
            )

    runtime_env_query_two_correlation = summary.get("runtime_env_query_two_correlation") or {}
    if runtime_env_query_two_correlation:
        lines.append("runtime-env/query-#2 coupling:")
        for state in runtime_env_query_two_correlation.get("states") or []:
            query_two_states = state.get("query_two_states") or []
            rendered_query_two_states = "; ".join(
                f"{query_two_state.get('state_label', '<none>')} [{', '.join(query_two_state.get('bundle_labels') or ['<none>'])}]"
                for query_two_state in query_two_states
            ) or "<none>"
            lines.append(
                f"- {state.get('runtime_env_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] -> {rendered_query_two_states}"
            )

    runtime_env_default_order_query_two_correlation = (
        summary.get("runtime_env_default_order_query_two_correlation") or {}
    )
    if runtime_env_default_order_query_two_correlation:
        lines.append("runtime-env/default-order/query-#2 fanout:")
        for state in runtime_env_default_order_query_two_correlation.get("states") or []:
            default_order_states = state.get("default_order_states") or []
            rendered_default_order_states_list: list[str] = []
            for default_order_state in default_order_states:
                query_two_states = default_order_state.get("query_two_states") or []
                rendered_query_two_states_list: list[str] = []
                for query_two_state in query_two_states:
                    rendered_query_two_state = (
                        f"{query_two_state.get('state_label', '<none>')} [{', '.join(query_two_state.get('bundle_labels') or ['<none>'])}]"
                    )
                    reset_order_states = query_two_state.get("reset_order_states") or []
                    if query_two_state.get("has_non_missing_reset_order_state"):
                        rendered_reset_order_states = "; ".join(
                            f"{reset_order_state.get('state_label', '<none>')} [{', '.join(reset_order_state.get('bundle_labels') or ['<none>'])}]"
                            for reset_order_state in reset_order_states
                        ) or "<none>"
                        rendered_query_two_state += (
                            f" -> cache-reset order: {rendered_reset_order_states}"
                        )
                    rendered_query_two_states_list.append(rendered_query_two_state)
                rendered_default_order_state = (
                    f"{default_order_state.get('state_label', '<none>')} [{', '.join(default_order_state.get('bundle_labels') or ['<none>'])}] => {'; '.join(rendered_query_two_states_list) or '<none>'}"
                )
                smart_query_alignment_states = (
                    default_order_state.get("smart_query_alignment_states") or []
                )
                if smart_query_alignment_states:
                    rendered_smart_query_alignment_states = "; ".join(
                        f"{alignment_state.get('state_label', '<none>')} [{', '.join(alignment_state.get('bundle_labels') or ['<none>'])}]"
                        for alignment_state in smart_query_alignment_states
                    )
                    rendered_default_order_state += (
                        f" -> smart-query/default-order alignment: {rendered_smart_query_alignment_states}"
                    )
                maintained_family_states = default_order_state.get("maintained_query_two_family_states") or []
                if maintained_family_states:
                    rendered_maintained_family_states = "; ".join(
                        f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                        for family_state in maintained_family_states
                    )
                    rendered_default_order_state += (
                        f" -> maintained query-#2 families: {rendered_maintained_family_states}"
                    )
                annotations: list[str] = []
                if default_order_state.get("stable_reset_order_across_query_two_fanout_present"):
                    annotations.append("stable cache-reset order across query-#2 fanout")
                elif default_order_state.get("query_two_reset_order_coupled"):
                    annotations.append("one-to-one query-#2→cache-reset-order")
                elif default_order_state.get("query_two_reset_order_fanout_present"):
                    annotations.append("cache-reset order fanout beneath query-#2")
                if default_order_state.get(
                    "shared_non_exact_maintained_query_two_family_across_query_two_fanout_present"
                ):
                    annotations.append(
                        "shared best maintained family across query-#2 fanout"
                    )
                elif default_order_state.get(
                    "shared_exact_maintained_query_two_family_across_query_two_fanout_present"
                ):
                    annotations.append(
                        "shared exact maintained family across query-#2 fanout"
                    )
                elif default_order_state.get(
                    "shared_maintained_query_two_family_across_query_two_fanout_present"
                ):
                    annotations.append("shared maintained family across query-#2 fanout")
                if annotations:
                    rendered_default_order_state += f" ({'; '.join(annotations)})"
                rendered_default_order_states_list.append(rendered_default_order_state)
            line = (
                f"- {state.get('runtime_env_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] -> default/query-#2: {'; '.join(rendered_default_order_states_list) or '<none>'}"
            )
            query_document_source_states = state.get("query_document_source_states") or []
            if query_document_source_states:
                rendered_query_document_source_states = "; ".join(
                    f"{query_document_source_state.get('state_label', '<none>')} [{', '.join(query_document_source_state.get('bundle_labels') or ['<none>'])}]"
                    for query_document_source_state in query_document_source_states
                ) or "<none>"
                line += f" -> query-document source: {rendered_query_document_source_states}"
            line_annotations: list[str] = []
            if state.get("shared_query_document_source_across_default_order_query_two_fanout_present"):
                line_annotations.append(
                    "shared replay/query-document source across default/query-#2 fanout"
                )
            if state.get(
                "shared_non_exact_maintained_query_two_family_across_default_order_query_two_fanout_present"
            ):
                line_annotations.append(
                    "shared best maintained family across default/query-#2 fanout"
                )
            elif state.get(
                "shared_exact_maintained_query_two_family_across_default_order_query_two_fanout_present"
            ):
                line_annotations.append(
                    "shared exact maintained family across default/query-#2 fanout"
                )
            elif state.get(
                "shared_maintained_query_two_family_across_default_order_query_two_fanout_present"
            ):
                line_annotations.append(
                    "shared maintained family across default/query-#2 fanout"
                )
            if line_annotations:
                line += f" ({'; '.join(line_annotations)})"
            lines.append(line)

    query_two_order_family_fanout = summary.get("query_two_order_family_fanout") or {}
    if query_two_order_family_fanout:
        lines.append("query-#2/order-family fanout:")
        for state in query_two_order_family_fanout.get("states") or []:
            default_order_states = state.get("default_order_states") or []
            replay_order_states = state.get("replay_order_states") or []
            reset_order_states = state.get("reset_order_states") or []
            rendered_default_order_states = "; ".join(
                f"{order_state.get('state_label', '<none>')} [{', '.join(order_state.get('bundle_labels') or ['<none>'])}]"
                for order_state in default_order_states
            ) or "<none>"
            rendered_replay_order_states = "; ".join(
                f"{order_state.get('state_label', '<none>')} [{', '.join(order_state.get('bundle_labels') or ['<none>'])}]"
                for order_state in replay_order_states
            ) or "<none>"
            rendered_reset_order_states = "; ".join(
                f"{order_state.get('state_label', '<none>')} [{', '.join(order_state.get('bundle_labels') or ['<none>'])}]"
                for order_state in reset_order_states
            ) or "<none>"
            line = (
                f"- {state.get('query_two_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] (order-fanout: {state.get('order_fanout_scope_label', 'none')}) -> default: {rendered_default_order_states} | replay: {rendered_replay_order_states} | cache-reset: {rendered_reset_order_states}"
            )
            maintained_family_states = state.get("maintained_query_two_family_states") or []
            if maintained_family_states:
                rendered_maintained_family_states = "; ".join(
                    f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                    for family_state in maintained_family_states
                )
                line += f" -> maintained query-#2 families: {rendered_maintained_family_states}"
            lines.append(line)

    query_two_later_query_fanout = summary.get("query_two_later_query_fanout") or {}
    if query_two_later_query_fanout:
        lines.append("query-#2/later-query fanout:")
        for state in query_two_later_query_fanout.get("states") or []:
            query_count_states = state.get("query_count_states") or []
            request_first_later_query_states = state.get("request_first_later_query_states") or []
            revealed_first_later_query_states = state.get("revealed_first_later_query_states") or []
            typed_plan_first_later_query_states = state.get("typed_plan_first_later_query_states") or []
            request_tail_states = state.get("request_tail_states") or []
            revealed_tail_states = state.get("revealed_tail_states") or []
            typed_plan_tail_states = state.get("typed_plan_tail_states") or []
            rendered_query_count_states = "; ".join(
                f"{query_count_state.get('state_label', '<none>')} [{', '.join(query_count_state.get('bundle_labels') or ['<none>'])}]"
                for query_count_state in query_count_states
            ) or "<none>"
            rendered_request_first_later_query_states = "; ".join(
                f"{query_state.get('state_label', '<none>')} [{', '.join(query_state.get('bundle_labels') or ['<none>'])}]"
                for query_state in request_first_later_query_states
            ) or "<none>"
            rendered_revealed_first_later_query_states = "; ".join(
                f"{query_state.get('state_label', '<none>')} [{', '.join(query_state.get('bundle_labels') or ['<none>'])}]"
                for query_state in revealed_first_later_query_states
            ) or "<none>"
            rendered_typed_plan_first_later_query_states = "; ".join(
                f"{query_state.get('state_label', '<none>')} [{', '.join(query_state.get('bundle_labels') or ['<none>'])}]"
                for query_state in typed_plan_first_later_query_states
            ) or "<none>"
            rendered_request_tail_states = "; ".join(
                f"{tail_state.get('state_label', '<none>')} [{', '.join(tail_state.get('bundle_labels') or ['<none>'])}]"
                for tail_state in request_tail_states
            ) or "<none>"
            rendered_revealed_tail_states = "; ".join(
                f"{tail_state.get('state_label', '<none>')} [{', '.join(tail_state.get('bundle_labels') or ['<none>'])}]"
                for tail_state in revealed_tail_states
            ) or "<none>"
            rendered_typed_plan_tail_states = "; ".join(
                f"{tail_state.get('state_label', '<none>')} [{', '.join(tail_state.get('bundle_labels') or ['<none>'])}]"
                for tail_state in typed_plan_tail_states
            ) or "<none>"
            line = (
                f"- {state.get('query_two_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] (later-query fanout: {state.get('later_query_fanout_scope_label', 'none')}) -> query-count: {rendered_query_count_states}"
            )
            if state.get("later_query_branch_fanout_present"):
                line += (
                    f" | first-later-query (branch fanout: {state.get('later_query_branch_fanout_scope_label', 'none')}): "
                    f"request: {rendered_request_first_later_query_states} | "
                    f"revealed: {rendered_revealed_first_later_query_states} | "
                    f"typed-plan: {rendered_typed_plan_first_later_query_states}"
                )
            elif state.get("deeper_later_query_fanout_present"):
                line += (
                    f" | first-later-query (aligned): request: {rendered_request_first_later_query_states} | "
                    f"revealed: {rendered_revealed_first_later_query_states} | "
                    f"typed-plan: {rendered_typed_plan_first_later_query_states}"
                )
            line += (
                f" | request-tail: {rendered_request_tail_states} | revealed-tail: {rendered_revealed_tail_states} | typed-plan-tail: {rendered_typed_plan_tail_states}"
            )
            lines.append(line)

    query_two_later_query_order_family_fanout = summary.get("query_two_later_query_order_family_fanout") or {}
    if query_two_later_query_order_family_fanout:
        lines.append("query-#2/later-query/order-family fanout:")
        for state in query_two_later_query_order_family_fanout.get("states") or []:
            default_order_states = state.get("default_order_states") or []
            replay_order_states = state.get("replay_order_states") or []
            reset_order_states = state.get("reset_order_states") or []
            rendered_default_order_states = "; ".join(
                f"{order_state.get('state_label', '<none>')} [{', '.join(order_state.get('bundle_labels') or ['<none>'])}]"
                for order_state in default_order_states
            ) or "<none>"
            rendered_replay_order_states = "; ".join(
                f"{order_state.get('state_label', '<none>')} [{', '.join(order_state.get('bundle_labels') or ['<none>'])}]"
                for order_state in replay_order_states
            ) or "<none>"
            rendered_reset_order_states = "; ".join(
                f"{order_state.get('state_label', '<none>')} [{', '.join(order_state.get('bundle_labels') or ['<none>'])}]"
                for order_state in reset_order_states
            ) or "<none>"
            line = (
                f"- {state.get('query_two_state_label', '<none>')} :: {state.get('later_query_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] (order-fanout: {state.get('order_fanout_scope_label', 'none')}) -> default: {rendered_default_order_states} | replay: {rendered_replay_order_states} | cache-reset: {rendered_reset_order_states}"
            )
            maintained_family_states = state.get("maintained_query_two_family_states") or []
            if maintained_family_states:
                rendered_maintained_family_states = "; ".join(
                    f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                    for family_state in maintained_family_states
                )
                line += f" -> maintained query-#2 families: {rendered_maintained_family_states}"
            lines.append(line)

    query_two_later_query_reset_query_two_fanout = summary.get("query_two_later_query_reset_query_two_fanout") or {}
    if query_two_later_query_reset_query_two_fanout:
        lines.append("query-#2/later-query/cache-reset-query-#2 fanout:")
        for state in query_two_later_query_reset_query_two_fanout.get("states") or []:
            cache_reset_query_two_states = state.get("cache_reset_query_two_states") or []
            rendered_cache_reset_query_two_states = "; ".join(
                f"{query_state.get('state_label', '<none>')} [{', '.join(query_state.get('bundle_labels') or ['<none>'])}]"
                for query_state in cache_reset_query_two_states
            ) or "<none>"
            line = (
                f"- {state.get('query_two_state_label', '<none>')} :: {state.get('later_query_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] -> cache-reset query #2: {rendered_cache_reset_query_two_states}"
            )
            maintained_family_states = state.get("maintained_query_two_family_states") or []
            if maintained_family_states:
                rendered_maintained_family_states = "; ".join(
                    f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                    for family_state in maintained_family_states
                )
                line += f" -> maintained query-#2 families: {rendered_maintained_family_states}"
            lines.append(line)

    query_two_later_query_reset_query_two_reset_order_fanout = summary.get("query_two_later_query_reset_query_two_reset_order_fanout") or {}
    if query_two_later_query_reset_query_two_reset_order_fanout:
        lines.append("query-#2/later-query/cache-reset-query-#2/reset-order fanout:")
        for state in query_two_later_query_reset_query_two_reset_order_fanout.get("states") or []:
            reset_order_states = state.get("reset_order_states") or []
            rendered_reset_order_states = "; ".join(
                f"{order_state.get('state_label', '<none>')} [{', '.join(order_state.get('bundle_labels') or ['<none>'])}]"
                for order_state in reset_order_states
            ) or "<none>"
            line = (
                f"- {state.get('query_two_state_label', '<none>')} :: {state.get('later_query_state_label', '<none>')} :: {state.get('cache_reset_query_two_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] -> cache-reset order: {rendered_reset_order_states}"
            )
            maintained_family_states = state.get("maintained_query_two_family_states") or []
            if maintained_family_states:
                rendered_maintained_family_states = "; ".join(
                    f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                    for family_state in maintained_family_states
                )
                line += f" -> maintained query-#2 families: {rendered_maintained_family_states}"
            lines.append(line)

    query_two_later_query_reset_branch_coupling = summary.get("query_two_later_query_reset_branch_coupling") or {}
    if query_two_later_query_reset_branch_coupling:
        lines.append("query-#2/later-query/cache-reset-branch coupling:")
        for state in query_two_later_query_reset_branch_coupling.get("states") or []:
            reset_branches = state.get("reset_branches") or []
            rendered_reset_branches_list: list[str] = []
            for branch in reset_branches:
                reset_order_states = branch.get("reset_order_states") or []
                rendered_branch_reset_orders = "; ".join(
                    f"{order_state.get('state_label', '<none>')} [{', '.join(order_state.get('bundle_labels') or ['<none>'])}]"
                    for order_state in reset_order_states
                ) or "<none>"
                rendered_branch = (
                    f"{branch.get('cache_reset_query_two_state_label', '<none>')} => {rendered_branch_reset_orders}"
                )
                maintained_family_states = branch.get("maintained_query_two_family_states") or []
                if maintained_family_states:
                    rendered_maintained_family_states = "; ".join(
                        f"{family_state.get('state_label', '<none>')} [{', '.join(family_state.get('bundle_labels') or ['<none>'])}]"
                        for family_state in maintained_family_states
                    )
                    rendered_branch += (
                        f" -> maintained query-#2 families: {rendered_maintained_family_states}"
                    )
                rendered_reset_branches_list.append(rendered_branch)
            rendered_reset_branches = "; ".join(rendered_reset_branches_list) or "<none>"
            coupling_label = (
                "one-to-one reset-query-#2→reset-order"
                if state.get("reset_branch_order_coupled", False)
                else "mixed"
            )
            line = (
                f"- {state.get('query_two_state_label', '<none>')} :: {state.get('later_query_state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}] (branch coupling: {coupling_label}) -> {rendered_reset_branches}"
            )
            lines.append(line)

    for surface in summary.get("surface_summaries") or []:
        lines.append(f"{surface.get('label', '<none>')}:")
        for state in surface.get("states") or []:
            lines.append(
                f"- {state.get('state_label', '<none>')} [{', '.join(state.get('bundle_labels') or ['<none>'])}]"
            )

    for note in summary.get("notes") or []:
        lines.append(f"selector note: {note}")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare maintained broader-expand probe artifacts against one or more split-harness bundles.")
    parser.add_argument("maintained_report_dir", type=pathlib.Path)
    parser.add_argument("split_bundle_dirs", nargs="+", type=pathlib.Path)
    parser.add_argument("--json", action="store_true", dest="json_output", help="emit JSON instead of the human summary")
    parser.add_argument("--write-json", type=pathlib.Path, help="also write the JSON report to this path")
    parser.add_argument(
        "--prior-family-report-json",
        type=pathlib.Path,
        help=(
            "optional prior multi-bundle family-summary JSON report; when provided, surface whether the "
            "current narrowed compatibility-target contract matches the prior report exactly"
        ),
    )
    command_capture_group = parser.add_mutually_exclusive_group()
    command_capture_group.add_argument(
        "--prefer-command-capture-compatible",
        action="store_true",
        help=(
            "for multi-bundle family summaries, prefer the compatible subset that also carries "
            "qmd/summary.json and qmd-after-llm-cache-reset/summary.json command-capture artifacts"
        ),
    )
    command_capture_group.add_argument(
        "--require-command-capture-compatible",
        action="store_true",
        help=(
            "for multi-bundle family summaries, require at least one compatible bundle that also carries "
            "qmd/summary.json and qmd-after-llm-cache-reset/summary.json command-capture artifacts"
        ),
    )
    args = parser.parse_args()

    input_split_bundle_compatibility = summarize_multi_split_bundle_input_compatibility(args.split_bundle_dirs)
    compatible_split_bundle_dirs = [
        pathlib.Path(bundle_dir)
        for bundle_dir in (input_split_bundle_compatibility.get("compatible_bundle_dirs") or [])
    ]
    command_capture_compatible_split_bundle_dirs = [
        pathlib.Path(bundle_dir)
        for bundle_dir in (input_split_bundle_compatibility.get("command_capture_compatible_bundle_dirs") or [])
    ]

    selected_split_bundle_dirs = compatible_split_bundle_dirs
    requested_selection_mode = "required-layout"
    if args.require_command_capture_compatible:
        requested_selection_mode = "require-command-capture-compatible"
    elif args.prefer_command_capture_compatible:
        requested_selection_mode = "prefer-command-capture-compatible"

    selection_mode = "required-layout"
    selection_fallback_reason = None
    if args.require_command_capture_compatible:
        if command_capture_compatible_split_bundle_dirs:
            selected_split_bundle_dirs = command_capture_compatible_split_bundle_dirs
            selection_mode = "require-command-capture-compatible"
        else:
            missing_command_capture = ", ".join(
                input_split_bundle_compatibility.get("required_command_capture_paths") or []
            )
            compatible_bundle_count = int(input_split_bundle_compatibility.get("compatible_bundle_count") or 0)
            command_capture_incompatible_bundle_summaries = (
                input_split_bundle_compatibility.get("command_capture_incompatible_bundle_summaries") or []
            )
            incompatible_details = render_incompatible_split_bundle_command_capture_summaries(
                command_capture_incompatible_bundle_summaries
            )
            suffix = (
                f"; compatible bundles missing command-capture artifacts: {incompatible_details}"
                if incompatible_details
                else ""
            )
            parser.error(
                "requested command-capture-compatible bundle subset, but none of the "
                f"{compatible_bundle_count} layout-compatible bundles carried the required command-capture artifacts: "
                f"{missing_command_capture}{suffix}"
            )
    elif args.prefer_command_capture_compatible:
        if command_capture_compatible_split_bundle_dirs:
            selected_split_bundle_dirs = command_capture_compatible_split_bundle_dirs
            selection_mode = "prefer-command-capture-compatible"
        else:
            selection_fallback_reason = "no-command-capture-compatible-bundles"

    input_split_bundle_compatibility["requested_selection_mode"] = requested_selection_mode
    input_split_bundle_compatibility["selection_mode"] = selection_mode
    if selection_fallback_reason is not None:
        input_split_bundle_compatibility["selection_fallback_reason"] = selection_fallback_reason
    input_split_bundle_compatibility["selected_bundle_count"] = len(selected_split_bundle_dirs)
    input_split_bundle_compatibility["selected_bundle_dirs"] = [
        str(bundle_dir.resolve(strict=False)) for bundle_dir in selected_split_bundle_dirs
    ]

    if len(selected_split_bundle_dirs) == 1:
        if args.prior_family_report_json is not None:
            parser.error("--prior-family-report-json only applies to multi-bundle family summaries")
        report = build_report(args.maintained_report_dir, selected_split_bundle_dirs[0])
        report["input_split_bundle_compatibility"] = input_split_bundle_compatibility
        rendered = render_human_report(report)
    else:
        if not selected_split_bundle_dirs:
            missing_layout = ", ".join(input_split_bundle_compatibility.get("required_layout_paths") or [])
            incompatible_bundle_summaries = input_split_bundle_compatibility.get("incompatible_bundle_summaries") or []
            incompatible_details = render_incompatible_split_bundle_layout_summaries(incompatible_bundle_summaries)
            suffix = f"; skipped bundles: {incompatible_details}" if incompatible_details else ""
            parser.error(
                "none of the provided split bundle dirs include the required multi-bundle qmd-state snapshot layout: "
                f"{missing_layout}{suffix}"
            )
        previous_summary = None
        if args.prior_family_report_json is not None:
            previous_summary = read_json(args.prior_family_report_json)
            if not isinstance(previous_summary, dict):
                parser.error(
                    f"--prior-family-report-json must point to a JSON object report, got {type(previous_summary).__name__}"
                )
        reports = [build_report(args.maintained_report_dir, split_bundle_dir) for split_bundle_dir in selected_split_bundle_dirs]
        if previous_summary is None:
            report = summarize_split_bundle_branch_selector_reports(reports)
        else:
            report = summarize_split_bundle_branch_selector_reports(
                reports,
                previous_summary=previous_summary,
            )
        report["input_split_bundle_compatibility"] = input_split_bundle_compatibility
        if args.prior_family_report_json is not None:
            report["prior_family_report_json"] = str(args.prior_family_report_json.resolve(strict=False))
        rendered = render_split_bundle_branch_selector_summary(report)

    if args.write_json:
        args.write_json.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.json_output:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
