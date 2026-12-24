"""Exercise installed entry points from outside the checkout."""

import json
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from urllib.request import urlopen

sample = Path(__file__).resolve().parents[1] / "examples/shop"
with tempfile.TemporaryDirectory() as cwd:
    report = json.loads(
        subprocess.check_output(
            ["codeatlas", str(sample), "--impact", "pricing"], cwd=cwd
        )
    )
    assert report["affected"] == ["checkout", "store"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen(
        ["codeatlas-web", str(sample), "--port", str(port)], cwd=cwd
    )

    def fetch(path):
        with urlopen(f"http://127.0.0.1:{port}" + path, timeout=3) as response:
            return response.read()

    try:
        for attempt in range(100):
            try:
                assert b"/static/app.js" in fetch("/")
                break
            except OSError:
                if proc.poll() is not None:
                    raise
                time.sleep(0.1)
        assert len(fetch("/static/app.js")) > 1000
        assert b".react-flow" in fetch("/static/app.css")
        assert json.loads(fetch("/graph"))["imports"] == report["imports"]
        assert fetch("/map.mmd").count(b"-->") == 2
        assert (
            json.loads(fetch("/source?module=checkout&line=1"))[0]["text"]
            == "import pricing"
        )
    finally:
        proc.terminate()
        proc.wait(timeout=10)
