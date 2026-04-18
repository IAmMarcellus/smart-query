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
        qmd collection remove "$collection_name" >/dev/null 2>&1 || true
        qmd cleanup >/dev/null 2>&1 || true
      )
    done
  fi

  rm -rf "$SMART_QUERY_RUNS_ROOT" "$QMD_RUNS_ROOT"
}
trap cleanup EXIT

capture_query_output() {
  local tool="$1"
  local mode="$2"
  local run_label="$3"
  local workdir="$4"
  local collection_name="$5"
  shift 5

  local capture_dir="$REPORT_DIR/$tool/$mode/$run_label"
  local stdout_path="$capture_dir/stdout.txt"
  local stderr_path="$capture_dir/stderr.txt"

  mkdir -p "$capture_dir"
  "$@" >"$stdout_path" 2>"$stderr_path"

  python3 - "$tool" "$mode" "$run_label" "$workdir" "$collection_name" "$stdout_path" "$stderr_path" <<'PY' >> "$REPORT_JSONL"
import json
import os
import pathlib
import re
import sys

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
stdout_text = pathlib.Path(stdout_path).read_text(encoding="utf-8")
stderr_text = pathlib.Path(stderr_path).read_text(encoding="utf-8")
combined = f"{stderr_text}\n{stdout_text}" if stderr_text else stdout_text
combined = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", combined)
combined = combined.replace("\r", "")
query_count = parse_query_count(combined)
expansion_prelude = parse_expansion_prelude(combined)
expansion_signature = normalize_expansion_signature(expansion_prelude)
query_document_path = os.environ.get("CAPTURE_QUERY_PATH")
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
    "query_document_path": query_document_path,
    "query_document_text": query_document_text,
    "query_document_signature": query_document_signature,
}))
PY

  printf '%s\n' "$capture_dir"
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

prepare_probe_run_dir() {
  local run_dir="$1"

  mkdir -p "$run_dir/fixtures/corpus"
  cp "$ROOT/fixtures/corpus-vsearch-query-shaped/"*.md "$run_dir/fixtures/corpus/"
}

run_fresh_split_probe() {
  local run="$1"
  local run_label="run-$run"
  local collection_name="sq-expand-probe-$$-$run"
  local smart_query_run_dir="$SMART_QUERY_RUNS_ROOT/$collection_name"
  local qmd_run_dir="$QMD_RUNS_ROOT/$collection_name"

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
    local replay_query_path
    local replay_query

    qmd collection add fixtures/corpus --name "$collection_name" --glob "**/*.md" >/dev/null
    qmd update "$collection_name" >/dev/null
    qmd embed -c "$collection_name" >/dev/null

    qmd_default_capture_dir="$(capture_query_output qmd-default default "$run_label" "$qmd_run_dir" "$collection_name" \
      qmd query "$QUERY" --collection "$collection_name" --json
    )"
    qmd_candidate_limit_capture_dir="$(capture_query_output qmd-candidate-limit candidate-limit "$run_label" "$qmd_run_dir" "$collection_name" \
      qmd query "$QUERY" --collection "$collection_name" --json -C 2
    )"
    qmd_no_rerank_capture_dir="$(capture_query_output qmd-no-rerank no-rerank "$run_label" "$qmd_run_dir" "$collection_name" \
      qmd query "$QUERY" --collection "$collection_name" --json --no-rerank
    )"

    for mode in default candidate-limit no-rerank; do
      local qmd_capture_dir
      local replay_args=()
      qmd_capture_dir="${qmd_default_capture_dir}"
      if [ "$mode" = "candidate-limit" ]; then
        qmd_capture_dir="${qmd_candidate_limit_capture_dir}"
        replay_args=(-C 2)
      elif [ "$mode" = "no-rerank" ]; then
        qmd_capture_dir="${qmd_no_rerank_capture_dir}"
        replay_args=(--no-rerank)
      fi

      if replay_query_path="$(build_revealed_typed_replay_query "$qmd_capture_dir")"; then
        replay_query="$(cat "$replay_query_path")"
        (
          cd "$smart_query_run_dir"
          CAPTURE_QUERY_PATH="$replay_query_path" capture_query_output smart-query-revealed-replay "$mode" "$run_label" "$smart_query_run_dir" "$collection_name" \
            "$SMART_QUERY_BIN" query "$replay_query" --collection "$collection_name" --json "${replay_args[@]}"
        ) >/dev/null
        (
          cd "$qmd_run_dir"
          CAPTURE_QUERY_PATH="$replay_query_path" capture_query_output qmd-revealed-replay "$mode" "$run_label" "$qmd_run_dir" "$collection_name" \
            qmd query "$replay_query" --collection "$collection_name" --json "${replay_args[@]}"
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

report_path, runs = sys.argv[1], int(sys.argv[2])
records = [json.loads(line) for line in open(report_path, encoding="utf-8")]

smart_query_groups = defaultdict(list)
revealed_replay_groups = defaultdict(list)
qmd_revealed_replay_groups = defaultdict(list)
qmd_groups = defaultdict(list)
for record in records:
    if record["tool"] == "smart-query":
        smart_query_groups[record["mode"]].append(record)
    elif record["tool"] == "smart-query-revealed-replay":
        revealed_replay_groups[record["mode"]].append(record)
    elif record["tool"] == "qmd-revealed-replay":
        qmd_revealed_replay_groups[record["mode"]].append(record)
    elif record["tool"].startswith("qmd-"):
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

print(
    f"Broader standalone expand-order probe on fixtures/corpus-vsearch-query-shaped ({runs} paired fresh smart-query/qmd reruns)"
)
print(f"raw capture report: {report_path}")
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
    query_doc_signature_counts = Counter(
        tuple(record.get("query_document_signature") or [])
        for record in group
        if record.get("query_document_path")
    )
    print(
        f"smart-query revealed typed replay {mode}: observed {len(order_counts)} distinct order(s) across {len(group)} run(s)"
    )
    for order, count in order_counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_query_docs = ", ".join(
        f"{count}x {'with' if value else 'without'} replay query"
        for value, count in sorted(query_doc_counts.items())
    )
    print(f"  replay-query docs: {rendered_query_docs}")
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
        f"qmd revealed typed replay {mode}: observed {len(order_counts)} distinct order(s) across {len(group)} run(s)"
    )
    for order, count in order_counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_query_docs = ", ".join(
        f"{count}x {'with' if value else 'without'} replay query"
        for value, count in sorted(query_doc_counts.items())
    )
    print(f"  replay-query docs: {rendered_query_docs}")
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
        "  overlap versus smart-query revealed typed replay: "
        f"{rendered_smart_replay_overlap or '<none>'}"
    )
    first = group[0]
    if first.get("query_document_path"):
        print(f"  sample replay query: {first['query_document_path']}")
        print(f"  sample replay query text: {render_query_document_text(first.get('query_document_text'))}")
    print(f"  sample raw stdout: {first['stdout_path']}")
    print(f"  sample raw stderr: {first['stderr_path']}")

for label in ("qmd-default", "qmd-candidate-limit", "qmd-no-rerank"):
    group = qmd_groups[label]
    mode = label.removeprefix("qmd-")
    smart_group = smart_query_groups[mode]
    replay_group = revealed_replay_groups.get(mode, [])
    qmd_replay_group = qmd_revealed_replay_groups.get(mode, [])
    smart_by_run = {record["run_label"]: record for record in smart_group}
    replay_by_run = {record["run_label"]: record for record in replay_group}
    qmd_replay_by_run = {record["run_label"]: record for record in qmd_replay_group}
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
    print(f"  overlap versus revealed typed smart-query replay: {rendered_replay_overlap}")
    rendered_replay_divergence = ", ".join(
        f"{count}x {value}"
        for value, count in replay_divergence.most_common()
    )
    print(f"  qmd vs revealed replay first divergence: {rendered_replay_divergence}")
    rendered_qmd_replay_overlap = ", ".join(
        f"{count}x {value}"
        for value, count in qmd_replay_overlap.most_common()
    )
    print(f"  overlap versus qmd revealed typed replay: {rendered_qmd_replay_overlap}")
    rendered_qmd_replay_divergence = ", ".join(
        f"{count}x {value}"
        for value, count in qmd_replay_divergence.most_common()
    )
    print(f"  qmd vs qmd revealed replay first divergence: {rendered_qmd_replay_divergence}")
    rendered_replay_query_signatures = ", ".join(
        f"{count}x {render_signature(signature)}"
        for signature, count in replay_query_signature_counts.most_common()
    )
    print(f"  revealed replay query signatures: {rendered_replay_query_signatures or '<none>'}")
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
        marker = f" [{', '.join(marker_parts)}]" if marker_parts else ""
        print(
            f"    - {record['run_label']}: {query_count} queries, {record['hit_count']} hits, {files}{marker}"
        )
        print(f"      signature: {render_signature(signature)}")
        if replay_record is not None:
            print(f"      revealed replay: {', '.join(replay_files)}")
            print(
                f"      replay query: {render_query_document_text(replay_record.get('query_document_text'))}"
            )
            print(
                f"      qmd vs replay: {replay_gap}; first difference {replay_divergence_detail}; "
                f"qmd-only {render_ordered_only(record['normalized_files'], replay_files)}; "
                f"replay-only {render_ordered_only(replay_files, record['normalized_files'])}"
            )
        if qmd_replay_record is not None:
            print(f"      qmd revealed replay: {', '.join(qmd_replay_files)}")
            print(
                f"      qmd vs qmd replay: {qmd_replay_gap}; first difference {qmd_replay_divergence_detail}; "
                f"qmd-only {render_ordered_only(record['normalized_files'], qmd_replay_files)}; "
                f"qmd-replay-only {render_ordered_only(qmd_replay_files, record['normalized_files'])}"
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
    first = group[0]
    workdirs = Counter(record["workdir"] for record in group)
    print(f"  fresh workdirs: {len(workdirs)} distinct")
    print(f"  sample workdir: {first['workdir']}")
    print(f"  sample collection: {first['collection_name']}")
    print(f"  sample raw stdout: {first['stdout_path']}")
    print(f"  sample raw stderr: {first['stderr_path']}")
PY
