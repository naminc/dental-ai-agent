"""Behavioral tests for the offline parts of the data preparation tools."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import auto_pipeline, get_links, upgrade_dataset


ROOT = Path(__file__).resolve().parents[1]


class ToolPipelineTests(unittest.TestCase):
    def test_import_and_help_work_without_api_key_from_another_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, "OPENAI_API_KEY": ""}
            for script in ("auto_pipeline.py", "upgrade_dataset.py", "get_links.py"):
                result = subprocess.run(
                    [sys.executable, "-X", "utf8", str(ROOT / "tools" / script), "--help"],
                    cwd=directory, env=env, capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(auto_pipeline.TOOLS_DIR, ROOT / "tools")
            self.assertEqual(upgrade_dataset.INPUT_PATH, ROOT / "tools/data/main/crawl_dental_dataset.json")
            self.assertEqual(get_links.DEFAULT_OUTPUT, ROOT / "tools/links/test2.txt")

    def test_cli_rejects_missing_key_and_input_without_external_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {**os.environ, "OPENAI_API_KEY": ""}
            result = subprocess.run(
                [sys.executable, str(ROOT / "tools/auto_pipeline.py"), "--mode", "raw"],
                cwd=directory, env=env, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("OPENAI_API_KEY", result.stderr)
            result = subprocess.run(
                [sys.executable, str(ROOT / "tools/upgrade_dataset.py"), "--input", "missing.json"],
                cwd=directory, env=env, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("Input file not found", result.stderr)

    def test_raw_pipeline_appends_checkpoint_and_rejects_corrupt_output(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            raw = base / "raw"
            raw.mkdir()
            (raw / "article.txt").write_text(
                "https://example.com/dental\nDental title\n" + "content " * 20,
                encoding="utf-8",
            )
            output = base / "result.json"
            output.write_text(json.dumps([{"id": "existing"}]), encoding="utf-8")
            with patch.object(auto_pipeline, "extract_dental_data_to_json", return_value=[{"id": "new"}]), patch.object(auto_pipeline.time, "sleep"):
                auto_pipeline.run_raw_pipeline(raw, output)
            self.assertEqual([row["id"] for row in json.loads(output.read_text(encoding="utf-8"))], ["existing", "new"])
            output.write_text(json.dumps([{"id": "new", "source": "https://example.com/dental"}]), encoding="utf-8")
            with patch.object(auto_pipeline, "extract_dental_data_to_json") as extract:
                auto_pipeline.run_raw_pipeline(raw, output)
                extract.assert_not_called()
            output.write_text("invalid JSON", encoding="utf-8")
            with patch.object(auto_pipeline, "extract_dental_data_to_json", return_value=[{"id": "new"}]):
                with self.assertRaises(json.JSONDecodeError):
                    auto_pipeline.run_raw_pipeline(raw, output)
            self.assertEqual(output.read_text(encoding="utf-8"), "invalid JSON")

    def test_crawl_pipeline_uses_mocked_http_and_preserves_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            links = base / "links.txt"
            links.write_text("https://example.com/dental\n", encoding="utf-8")
            output = base / "crawl.json"
            response = type("Response", (), {"text": "<html><body><article><h1>Title</h1>" + "dental text " * 30 + "</article></body></html>", "raise_for_status": lambda self: None})()
            def extract(article, client=None):
                return [{"id": "dental-01", "title": article["title"], "source": article["url"]}]
            with patch.object(auto_pipeline.requests, "get", return_value=response), patch.object(auto_pipeline, "extract_dental_data_to_json", side_effect=extract), patch.object(auto_pipeline.time, "sleep"):
                auto_pipeline.run_crawl_pipeline(links, output)
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), [{"id": "dental-01", "title": "Title", "source": "https://example.com/dental"}])
            with patch.object(auto_pipeline.requests, "get") as request:
                auto_pipeline.run_crawl_pipeline(links, output)
                request.assert_not_called()

    def test_existing_link_file_is_protected_before_search(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "links.txt"
            output.write_text("old\n", encoding="utf-8")
            with patch.object(get_links, "DDGS") as search:
                with self.assertRaises(FileExistsError):
                    get_links.get_links(output_file=output)
                search.assert_not_called()
            self.assertEqual(output.read_text(encoding="utf-8"), "old\n")

    def test_link_collection_deduplicates_and_closes_search_client(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "links.txt"
            fake = SimpleNamespace(text=lambda *args, **kwargs: [
                {"href": "https://example.com/article"},
                {"href": "https://example.com/article"},
                {"href": "https://example.com/tag/article"},
            ])
            with patch.object(get_links, "TRUSTED_DOMAINS", ["example.com"]), patch.object(get_links, "KEYWORDS", ["dental"]), patch.object(get_links, "DDGS") as search, patch.object(get_links.time, "sleep"):
                search.return_value.__enter__.return_value = fake
                get_links.get_links(output_file=output)
                search.return_value.__exit__.assert_called_once()
            self.assertEqual(output.read_text(encoding="utf-8"), "https://example.com/article\n")

    def test_link_collection_does_not_write_when_all_searches_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "links.txt"
            with patch.object(get_links, "TRUSTED_DOMAINS", ["example.com"]), patch.object(get_links, "KEYWORDS", ["dental"]), patch.object(get_links, "DDGS") as search, patch.object(get_links.time, "sleep"):
                search.return_value.__enter__.return_value.text.side_effect = RuntimeError("search offline")
                with self.assertRaises(RuntimeError):
                    get_links.get_links(output_file=output)
            self.assertFalse(output.exists())

    def test_extraction_keeps_json_schema_and_source_order(self):
        payload = {"data": [
            {"title": "A", "section": "First", "content": "one", "metadata": {"disease": "Caries"}},
            {"title": "B", "section": "Second", "content": "two", "metadata": {"disease": "Caries"}},
        ]}
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]),
        )))
        article = {"url": "https://example.com/dental", "title": "Dental", "text": "article", "source_name": "example.com"}
        rows = auto_pipeline.extract_dental_data_to_json(article, client=client)
        self.assertEqual([row["section"] for row in rows], ["First", "Second"])
        self.assertEqual([row["id"] for row in rows], ["caries-first-example-01", "caries-second-example-02"])
        self.assertEqual(list(rows[0]), ["id", "title", "section", "content", "source", "source_name", "metadata"])

    def test_checkpoint_write_failure_preserves_previous_file(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "checkpoint.json"
            output.write_text('[{"id":"old"}]', encoding="utf-8")
            with patch.object(upgrade_dataset.json, "dump", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    upgrade_dataset.save_checkpoint([{"id": "new"}], output)
            self.assertEqual(output.read_text(encoding="utf-8"), '[{"id":"old"}]')
            self.assertEqual(list(Path(directory).iterdir()), [output])
            self.assertEqual(upgrade_dataset.load_existing_progress(output), [{"id": "old"}])

    def test_upgrade_resumes_by_id_and_closes_client(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "source.json"
            output = base / "output.json"
            source.write_text(json.dumps([
                {"id": "old", "title": "First", "content": "one"},
                {"id": "new", "title": "Second", "content": "two"},
            ]), encoding="utf-8")
            output.write_text(json.dumps([{"id": "old", "content": "already upgraded"}]), encoding="utf-8")
            with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}), patch.object(sys, "argv", ["upgrade_dataset.py", "--input", str(source), "--output", str(output)]), patch.object(upgrade_dataset, "_openai_client") as create_client, patch.object(upgrade_dataset, "call_openai", return_value={"summary": "summary", "content_md": "markdown"}) as call:
                upgrade_dataset.main()
            call.assert_called_once()
            create_client.return_value.close.assert_called_once()
            rows = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual([row["id"] for row in rows], ["old", "new"])
            self.assertEqual(rows[0]["content"], "already upgraded")
            self.assertEqual(rows[1]["content"], "markdown")

    def test_pipeline_write_failure_preserves_previous_file(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result.json"
            output.write_text('[{"id":"old"}]', encoding="utf-8")
            with patch.object(auto_pipeline.json, "dump", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    auto_pipeline._save_dataset([{"id": "new"}], output)
            self.assertEqual(output.read_text(encoding="utf-8"), '[{"id":"old"}]')
            self.assertEqual(list(Path(directory).iterdir()), [output])


if __name__ == "__main__":
    unittest.main()
