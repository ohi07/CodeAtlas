import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from codeatlas.__main__ import main
from codeatlas.services import explain, source_span


class ExplanationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "sample.py"
        self.path.write_bytes(b"# coding: latin-1\n# caf\xe9\nvalue = 1\n# private")

    def cli(self, *args):
        out = io.StringIO()
        with patch.object(sys, "argv", ["codeatlas", str(self.root), *args]), redirect_stdout(out):
            main()
        return json.loads(out.getvalue())["explanation"]

    @patch("http.client.HTTPConnection")
    def test_preview_stays_offline(self, conn):
        self.assertNotIn("span", self.cli("--explain", "sample"))
        result = self.cli("--explain", "sample", "--lines", "2:3")
        self.assertEqual(result["span"], {"start": 2, "end": 3, "text": "# café\nvalue = 1\n"})
        conn.assert_not_called()

    @patch("http.client.HTTPConnection")
    def test_only_selected_text_sent(self, conn):
        client = conn.return_value
        response = client.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"response":"sample.py:2"}'
        with patch("codeatlas.__main__.persist", side_effect=lambda r: json.dumps(r)) as save:
            result = self.cli("--explain", "sample", "--lines", "2:2", "--model", "local", "--neo4j")
        self.assertNotIn("explanation", json.loads(save.call_args.args[0]["snapshot"]))
        prompt = json.loads(client.request.call_args.args[2])["prompt"]
        self.assertIn(json.dumps(result["sources"]), prompt)
        self.assertNotIn("private", prompt)
        self.assertNotIn("value = 1", prompt)

    @patch("http.client.HTTPConnection")
    def test_incorrect_summary_cannot_replace_scanner_evidence(self, conn):
        self.path.write_text("import pricing\nimport store\nimport pricing\n")
        for name in ("pricing.py", "store.py"):
            (self.root / name).touch()
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"response":"There are no imports."}'
        for status in (200, 503):
            response.status = status
            answer = self.cli("--explain", "sample", "--lines", "3:3", "--model", "local")
            self.assertEqual(answer["verified_imports"], [
                {"file": "sample.py", "line": 3, "imports": "pricing"}
            ])
            if status == 200:
                self.assertIs(answer["summary_verified"], False)
            else:
                self.assertIn("error", answer)

    def test_invalid_ranges(self):
        for selection in ("", "0:1", "1", "2:1", "1:81", "4:5"):
            with self.subTest(selection=selection), self.assertRaises(ValueError):
                source_span(self.root, self.path.name, selection)
        self.path.write_text("x" * 8193)
        with self.assertRaises(ValueError):
            source_span(self.root, self.path.name, "1:1")
        with self.assertRaises(ValueError):
            source_span(self.root, __file__, "1:1")

    def test_requires_explain(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.cli("--lines", "1:1")

    @patch("http.client.HTTPConnection")
    def test_malformed_response_keeps_evidence(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        for body in (b'[]', b'{"response":null}', b'{"response":" "}'):
            response.read.return_value = body
            result = explain({"file": "sample.py"}, "local")
            self.assertIn("error", result)
            self.assertEqual(result["sources"]["file"], "sample.py")
