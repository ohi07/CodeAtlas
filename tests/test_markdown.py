import unittest
from codeatlas.markdown import impact_report


class MarkdownTests(unittest.TestCase):
    def test_deletion(self):
        report = impact_report(dict(
            base="old", head="new", files=["a.py"], changed_symbols=["a.py::f"],
            tests={"test_b.py": dict(revision="old", path=["test_b", "a"],
                                     symbol_paths=[["test_b.py::go", "a.py::f"]])}))
        for expected in ("base revision", "test_b.py::go", "a.py::f", " → "):
            self.assertIn(expected, report)

    def test_unusual_names_and_empty_tests(self):
        report = impact_report(dict(base="a", head="b", files=["a`\n# heading"],
                                    changed_symbols=[], tests={}))
        self.assertNotIn("\n# heading", report)
        self.assertIn("No test paths", report)
