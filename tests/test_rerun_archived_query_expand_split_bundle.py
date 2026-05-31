from __future__ import annotations

import json
import pathlib
import sqlite3
import tempfile
import unittest

SCRIPT_DIR = pathlib.Path(__file__).resolve().parents[1] / "scripts"
import sys

sys.path.insert(0, str(SCRIPT_DIR))
import rerun_archived_query_expand_split_bundle as rerun_bundle


class RerunArchivedQueryExpandSplitBundleTests(unittest.TestCase):
    def test_load_archived_documents_reads_active_docs_from_qmd_sqlite(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            sqlite_path = pathlib.Path(temp_dir) / "index.sqlite"
            connection = sqlite3.connect(sqlite_path)
            try:
                connection.executescript(
                    """
                    CREATE TABLE store_collections (
                        name TEXT,
                        path TEXT,
                        pattern TEXT,
                        ignore_patterns TEXT,
                        include_by_default INTEGER,
                        update_command TEXT,
                        context TEXT
                    );
                    CREATE TABLE documents (
                        id INTEGER PRIMARY KEY,
                        collection TEXT,
                        path TEXT,
                        title TEXT,
                        hash TEXT,
                        created_at TEXT,
                        modified_at TEXT,
                        active INTEGER
                    );
                    CREATE TABLE content (
                        hash TEXT,
                        doc TEXT,
                        created_at TEXT
                    );
                    """
                )
                connection.execute(
                    "INSERT INTO store_collections VALUES (?, ?, ?, NULL, 1, NULL, NULL)",
                    ("archived-collection", "/tmp/corpus", "**/*.md"),
                )
                connection.execute(
                    "INSERT INTO content VALUES (?, ?, ?)",
                    ("hash-a", "# Alpha\nfirst body\n", "2026-05-31T00:00:00Z"),
                )
                connection.execute(
                    "INSERT INTO content VALUES (?, ?, ?)",
                    ("hash-b", "# Beta\nsecond body\n", "2026-05-31T00:00:00Z"),
                )
                connection.execute(
                    "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (1, "archived-collection", "nested/alpha.md", "Alpha", "hash-a", "", "", 1),
                )
                connection.execute(
                    "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (2, "archived-collection", "beta.md", "Beta", "hash-b", "", "", 1),
                )
                connection.commit()
            finally:
                connection.close()

            collection, glob, documents = rerun_bundle.load_archived_documents(sqlite_path)

            self.assertEqual(collection, "archived-collection")
            self.assertEqual(glob, "**/*.md")
            self.assertEqual([document.relative_path.as_posix() for document in documents], ["beta.md", "nested/alpha.md"])
            self.assertEqual(documents[0].body, "# Beta\nsecond body\n")
            self.assertEqual(documents[1].title, "Alpha")

    def test_extract_command_args_strips_original_binary(self) -> None:
        summary = {
            "command_argv_effective": [
                "/old/path/smart-query",
                "query",
                "expand: retrieval",
                "--collection",
                "demo",
                "--json",
            ]
        }
        self.assertEqual(
            rerun_bundle.extract_command_args(summary),
            ["query", "expand: retrieval", "--collection", "demo", "--json"],
        )

    def test_parse_smart_query_order_from_stdout_prefers_source_path(self) -> None:
        stdout = json.dumps(
            [
                {
                    "file": "qmd://demo/alpha.md",
                    "source": {"path": "qmd://demo/source-alpha.md"},
                },
                {
                    "file": "qmd://demo/beta.md",
                },
            ]
        )
        self.assertEqual(
            rerun_bundle.parse_smart_query_order_from_stdout(stdout),
            ["qmd://demo/source-alpha.md", "qmd://demo/beta.md"],
        )

    def test_update_top_level_summary_rewrites_orders_and_divergence(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            bundle_dir = pathlib.Path(temp_dir)
            rerun_bundle.write_json(
                bundle_dir / "summary.json",
                {
                    "qmd_replay_order": ["qmd://demo/epsilon.md", "qmd://demo/beta.md"],
                    "smart_query_replay_order": ["qmd://demo/beta.md", "qmd://demo/epsilon.md"],
                },
            )

            rerun_bundle.update_top_level_summary(
                bundle_dir,
                {
                    "smart_query_order": ["qmd://demo/epsilon.md"],
                    "smart_query_replay_order": ["qmd://demo/epsilon.md", "qmd://demo/beta.md"],
                    "smart_query_replay_lex_only_order": ["qmd://demo/epsilon.md"],
                    "smart_query_replay_vec_only_order": ["qmd://demo/beta.md"],
                },
            )

            payload = rerun_bundle.read_json(bundle_dir / "summary.json")
            self.assertEqual(payload["smart_query_replay_order"], ["qmd://demo/epsilon.md", "qmd://demo/beta.md"])
            self.assertEqual(payload["qmd_vs_smart_query_replay_first_divergence"], "none")


if __name__ == "__main__":
    unittest.main()
