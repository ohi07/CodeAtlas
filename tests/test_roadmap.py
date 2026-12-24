import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from codeatlas.analysis import cycles, mermaid
from codeatlas.history import compare, history
from codeatlas.scan import scan
from codeatlas.services import explain, preview


class Project(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def put(self, name, content):
        f = self.root / name
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_text(content, encoding="utf-8")
        return f

    def test_packages(self):
        self.put(
            "pkg/sub/a.py",
            "from .. import util as u\nfrom ... import bad\nimport os\nu.go()",
        )
        self.put("pkg/util.py", "def go():pass")
        self.put("bad.py", "")
        self.put("skip.py", "")
        r = scan(self.root, ignore=["skip*"])
        self.assertEqual(r["imports"]["pkg.sub.a"], ["pkg.util"])
        self.assertEqual(r["links"][0]["symbol"], "go")
        self.assertEqual(
            [u["reason"] for u in r["unresolved"]],
            ["beyond package root", "external or unknown"],
        )
        self.assertNotIn("skip", r["imports"])

    def test_quality(self):
        self.put(
            "a.py",
            "def f(x):\n while x:\n  if x>1: break\n  x-=1\n return x\n return 0",
        )
        flow = scan(self.root)["symbols"]["a"][0]["flow"]
        self.assertEqual(flow["complexity"], 3)
        self.assertEqual(flow["unreachable"], [6])
        self.assertEqual(flow["blocks"]["4:2"]["next"], ["2:1"])

    def test_graph(self):
        g = {"a": ["b", "c"], "b": ["d"], "c": ["d"], "d": []}
        self.assertFalse(cycles(g))
        self.assertEqual(mermaid(g).count("-->"), 4)
        g["d"] = ["c"]
        self.assertEqual(cycles(g), [["c", "d"]])

    def test_cache(self):
        a = self.put("a.py", "import b")
        b = self.put("b.py", "")
        cache = self.root / ".cache"
        self.assertEqual(scan(self.root), scan(self.root, cache=cache))
        with patch("codeatlas.scan.python", side_effect=AssertionError):
            self.assertEqual(scan(self.root, cache=cache)["imports"]["a"], ["b"])
        b.unlink()
        self.assertEqual(scan(self.root), scan(self.root, cache=cache))
        a.write_text("import c")
        self.put("c.py", "import a")
        self.assertEqual(scan(self.root), scan(self.root, cache=cache))

    def test_ambiguous(self):
        self.put("a.py", "from b import g\nfrom c import g\ng()")
        for name in ["b", "c"]:
            self.put(name + ".py", "def g():pass")
        self.assertEqual(scan(self.root)["links"][0]["status"], "ambiguous")

    @unittest.skipUnless(
        all(
            importlib.util.find_spec(x)
            for x in ("tree_sitter", "tree_sitter_typescript", "tree_sitter_javascript")
        ),
        "optional language parsers",
    )
    def test_languages(self):
        self.put(
            "a.ts",
            "import D,{f as g} from './b'; export class C extends D { m(){g()} }",
        )
        self.put("b.js", "export default class D{}; export function f(){}")
        self.put("c.tsx", "import './a'; const x = <div/>")
        r = scan(self.root)
        self.assertEqual(r["imports"]["c.tsx"], ["a.ts"])
        self.assertEqual([l["symbol"] for l in r["links"]], ["D", "f"])

    def test_offline(self):
        self.put("a.py", "import b")
        self.put("b.py", "")
        with patch(
            "http.client.HTTPConnection.request", side_effect=OSError
        ) as request:
            context = preview(scan(self.root), "a")
            request.assert_not_called()
            answer = explain(context, "missing")
            self.assertIn("error", answer)
            self.assertEqual(answer["sources"]["imports"]["b"]["lines"], [1])

    def test_diff(self):
        def git(*args):
            return subprocess.check_output(
                [
                    "git",
                    "-c",
                    "user.name=Fixture",
                    "-c",
                    "user.email=test@example.org",
                    "-c",
                    "commit.gpgsign=false",
                    *args,
                ],
                cwd=self.root,
            )

        git("init", "-q")
        a = self.put("a.py", "def f():return 1")
        self.put("b.py", "from a import f\ndef run():return f()")
        self.put("tests/test_b.py", "from b import run\ndef test_b():run()")
        git("add", ".")
        git("commit", "-qm", "initial")
        a.write_text("def f():return 2")
        git("commit", "-qam", "change f")
        self.assertEqual(history(self.root)["churn"]["a.py"], 2)
        result = compare(self.root, "HEAD~1")
        self.assertEqual(result["changed_symbols"], ["a.py::f"])
        test = result["tests"]["tests/test_b.py"]
        self.assertEqual(test["path"], ["tests.test_b", "b", "a"])
        self.assertEqual(
            test["symbol_paths"], [["tests/test_b.py::test_b", "b.py::run", "a.py::f"]]
        )
        a.unlink()
        git("commit", "-qam", "delete")
        self.assertIn("tests/test_b.py", compare(self.root, "HEAD~1")["tests"])

    def test_model_success(self):
        self.put("a.py", "def go():pass")
        context = preview(scan(self.root), "a")
        with patch("http.client.HTTPConnection") as connection:
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"response":"See a.py line 1"}'
            answer = explain(context, "local")
            self.assertEqual(answer["summary"], "See a.py line 1")
            self.assertEqual(answer["sources"]["definitions"][0]["line"], 1)
            connection.assert_called_once_with("127.0.0.1", 11434, timeout=45)

    @unittest.skipUnless(importlib.util.find_spec("neo4j"), "optional neo4j driver")
    def test_snapshot(self):
        from codeatlas.services import persist
        from unittest.mock import MagicMock

        self.put("a.py", "import b")
        self.put("b.py", "")
        tx = MagicMock()
        with (
            patch.dict(os.environ, NEO4J_PASSWORD="fixture"),
            patch("neo4j.GraphDatabase.driver") as driver,
        ):
            session = driver.return_value.__enter__.return_value.session.return_value.__enter__.return_value
            session.execute_write.side_effect = lambda write: write(tx)
            snapshot = persist(scan(self.root))
        self.assertEqual(tx.run.call_count, 3)
        self.assertEqual(
            tx.run.call_args.kwargs,
            {"id": snapshot, "edges": [{"src": "a", "dst": "b", "lines": [1]}]},
        )

    def test_package_root(self):
        self.put("__init__.py", "from . import tools")
        self.put("tools.py", "from . import missing")
        r = scan(self.root, package="shop")
        self.assertEqual(r["imports"]["shop"], ["shop.tools"])
        self.assertEqual(r["unresolved"][0]["member"], "missing")
