import subprocess
import tempfile
import unittest
from pathlib import Path

from codeatlas.history import compare
from codeatlas.scan import scan, impact


class NativeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def put(self, name, content=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf8")

    def test_java(self):
        self.put("client/Main.java", "/* import demo.Fake;\n */\nimport demo.Price;")
        self.put("server/Price.java", "package demo;")
        report = scan(self.root)
        self.assertEqual(report["evidence"]["client/Main.java"]["server/Price.java"]["lines"], [3])
        self.put("legacy/Price.java", "package demo;")
        report = scan(self.root)
        self.assertEqual(report["imports"]["client/Main.java"], [])
        self.assertIn("ambiguous", report["unresolved"][0]["reason"])

    def test_cpp(self):
        self.put("src/main.cpp", '#include <vector>\n# include "a.h"\n#include "a.h"')
        self.put("src/a.h", '#include "../b.hpp"')
        self.put("a.h")
        self.put("b.hpp")
        r = scan(self.root)
        self.assertEqual(r["evidence"]["src/main.cpp"]["src/a.h"]["lines"], [2, 3])
        self.assertEqual(impact(r["imports"], "b.hpp"), ["src/a.h", "src/main.cpp"])

    def test_rust(self):
        self.put("src/lib.rs", "pub mod api;")
        self.put("src/api/mod.rs", "mod types;")
        self.put("src/api/types.rs")
        cache = self.root / ".cache"
        report = scan(self.root, cache=cache)
        self.assertEqual(report, scan(self.root, cache=cache))
        self.assertEqual(report["imports"]["src/api/mod.rs"], ["src/api/types.rs"])
        self.put("src/api.rs")
        self.assertEqual(scan(self.root, cache=cache)["imports"]["src/lib.rs"], [])

    def test_go_revision(self):
        def git(*args):
            subprocess.run(["git", "-c", "user.name=Tester", "-c", "user.email=t@example.org",
                            *args], cwd=self.root, check=True, capture_output=True)
        self.put("go.mod", "module example.org/shop\n")
        self.put("app_test.go", 'package app\nimport (\n p "example.org/shop/price"\n)')
        self.put("price/a.go", "package price")
        self.put("price/a_test.go", "package price")
        self.assertEqual(scan(self.root)["imports"]["app_test.go"], ["price/a.go"])
        git("init")
        git("add", ".")
        git("commit", "-m", "initial")
        self.put("price/a.go", "package price\nconst Amount = 3")
        git("commit", "-am", "price")
        diff = compare(self.root, "HEAD~1")
        self.assertEqual(diff["tests"]["app_test.go"]["path"], ["app_test.go", "price/a.go"])
