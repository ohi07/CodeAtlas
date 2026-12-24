import tempfile
import unittest
from pathlib import Path

from codeatlas.scan import impact, scan


class GraphTests(unittest.TestCase):
    def test_shop(self):
        graph = scan("examples/shop")["imports"]
        self.assertEqual(impact(graph, "pricing"), ["checkout", "store"])
        self.assertEqual(impact(graph, "store"), [])

    def test_cycle(self):
        self.assertEqual(impact({"a": ["b"], "b": ["a"]}, "a"), ["b"])

    def test_relative_and_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "pkg"
            pkg.mkdir()
            (pkg / "a.py").write_text("from . import b")
            (pkg / "b.py").write_text("raise RuntimeError()")
            (pkg / "bad.py").write_text("if")
            report = scan(tmp)
            self.assertEqual(report["imports"]["pkg.a"], ["pkg.b"])
            self.assertEqual(report["skipped"], ["pkg/bad.py"])
