"""Run with an installed CodeAtlas package."""

import sys
import tempfile
import time
import tracemalloc
from pathlib import Path
from codeatlas.scan import scan

count = int(sys.argv[1]) if len(sys.argv) > 1 else 5000
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "src"
    root.mkdir()
    for i in range(count):
        source = f"import m{i - 1}\n" if i else ""
        (root / f"m{i}.py").write_text(source + f"def value(): return {i}\n")
    for mode in ["clean", "populate", "warm", "edited"]:
        if mode == "edited":
            (root / "m0.py").write_text("def value(): return -1\n")
        tracemalloc.start()
        start = time.perf_counter()
        result = scan(root, cache=None if mode == "clean" else Path(temp) / "cache")
        elapsed = time.perf_counter() - start
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        assert len(result["imports"]) == count
        print(
            mode,
            round(elapsed, 3),
            "s",
            round(peak / 2**20, 1),
            "MiB peak Python allocations",
        )
        del result
