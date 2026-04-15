#!/usr/bin/env bash
set -euo pipefail

RUNS="${1:-${QUERY_BROADER_PROBE_RUNS:-3}}"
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
QUERY="vec: trustworthy retrieval"
COLLECTION="sq-query-probe-$$"
WORKDIR="$(mktemp -d)"
REPORT_JSONL="$WORKDIR/probe-results.jsonl"

cleanup() {
  if [ -d "$WORKDIR" ]; then
    (
      cd "$WORKDIR" >/dev/null 2>&1 || exit 0
      qmd collection remove "$COLLECTION" >/dev/null 2>&1 || true
      qmd cleanup >/dev/null 2>&1 || true
    )
    rm -rf "$WORKDIR"
  fi
}
trap cleanup EXIT

normalize_query_output() {
  local tool="$1"
  local mode="$2"
  python3 -c '
import json
import re
import sys

tool, mode = sys.argv[1:3]
text = sys.stdin.read()
text = re.sub(r"\\x1b\[[0-9;?]*[A-Za-z]", "", text)
text = text.replace("\r", "")
match = re.search(r"Structured search:\s+(\d+)\s+queries", text)
query_count = int(match.group(1)) if match else None
start = text.find("[")
if start == -1:
    raise SystemExit(f"{tool} {mode}: no JSON array found in output\n{text}")
items = json.loads(text[start:])
print(json.dumps({
    "tool": tool,
    "mode": mode,
    "query_count": query_count,
    "files": [item.get("file") for item in items],
    "scores": [item.get("score") for item in items],
}))
' "$tool" "$mode"
}

mkdir -p "$WORKDIR/fixtures/corpus"
cp "$ROOT/fixtures/corpus-vsearch-query-shaped/"*.md "$WORKDIR/fixtures/corpus/"

cargo build -q --manifest-path "$ROOT/Cargo.toml" -p smart-query-cli

(
  cd "$WORKDIR"

  "$SMART_QUERY_BIN" collection add "$COLLECTION" fixtures/corpus --glob "**/*.md" >/dev/null
  "$SMART_QUERY_BIN" embed -c "$COLLECTION" >/dev/null

  qmd collection add fixtures/corpus --name "$COLLECTION" --glob "**/*.md" >/dev/null
  qmd update "$COLLECTION" >/dev/null
  qmd embed -c "$COLLECTION" >/dev/null

  "$SMART_QUERY_BIN" query "$QUERY" --collection "$COLLECTION" --json \
    | normalize_query_output smart-query default >> "$REPORT_JSONL"
  "$SMART_QUERY_BIN" query "$QUERY" --collection "$COLLECTION" --json --all \
    | normalize_query_output smart-query all >> "$REPORT_JSONL"

  for run in $(seq 1 "$RUNS"); do
    qmd query "$QUERY" --collection "$COLLECTION" --json 2>&1 \
      | normalize_query_output qmd-default "run-$run" >> "$REPORT_JSONL"
    qmd query "$QUERY" --collection "$COLLECTION" --json --all 2>&1 \
      | normalize_query_output qmd-all "run-$run" >> "$REPORT_JSONL"
  done
)

python3 - "$REPORT_JSONL" "$RUNS" <<'PY'
import json
import sys
from collections import Counter, defaultdict

report_path, runs = sys.argv[1], int(sys.argv[2])
records = [json.loads(line) for line in open(report_path, encoding="utf-8")]

smart_query = {(record["tool"], record["mode"]): record for record in records if record["tool"] == "smart-query"}
qmd_groups = defaultdict(list)
for record in records:
    if record["tool"].startswith("qmd-"):
        qmd_groups[record["tool"]].append(record)

print(f"Broader routed query vec-order probe on fixtures/corpus-vsearch-query-shaped ({runs} qmd reruns)")
for mode in ("default", "all"):
    record = smart_query[("smart-query", mode)]
    files = ", ".join(record["files"])
    scores = ", ".join(str(score) for score in record["scores"])
    print(f"smart-query {mode}: {files}")
    print(f"  scores: {scores}")

for label in ("qmd-default", "qmd-all"):
    group = qmd_groups[label]
    counts = Counter(tuple(record["files"]) for record in group)
    query_counts = Counter(record["query_count"] for record in group)
    print(f"{label}: observed {len(counts)} distinct order(s) across {len(group)} run(s)")
    for order, count in counts.most_common():
        print(f"  - {count}x: {', '.join(order)}")
    rendered_counts = ", ".join(
        f"{count}x {value if value is not None else '?'} queries"
        for value, count in sorted(query_counts.items(), key=lambda item: (item[0] is None, item[0]))
    )
    print(f"  structured-query preludes: {rendered_counts}")
PY
