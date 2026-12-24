import os
import subprocess
import tokenize
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from .scan import scan
from .analysis import mermaid
from .history import history

app = FastAPI(title="CodeAtlas", docs_url=None, redoc_url=None)
root = Path(os.getenv("CODEATLAS_ROOT", "examples/shop")).resolve()
assets = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=assets))


@app.get("/")
def dashboard():
    return FileResponse(assets / "index.html")


@app.get("/graph")
def graph():
    return scan(
        root, cache=os.getenv("CODEATLAS_CACHE"), package=os.getenv("CODEATLAS_PACKAGE")
    )


@app.get("/map.mmd")
def diagram():
    return PlainTextResponse(mermaid(graph()["imports"]))


@app.get("/history")
def commits():
    try:
        if (
            Path(
                subprocess.check_output(
                    ["git", "-C", str(root), "rev-parse", "--show-toplevel"], text=True
                ).strip()
            ).resolve()
            == root
        ):
            return history(root)
    except (OSError, subprocess.CalledProcessError):
        pass
    raise HTTPException(404, "Select a Git repository root to view commits.")


@app.get("/source")
def source(module: str, line: int):
    report = graph()
    if module not in report["files"] or line < 1:
        raise HTTPException(404)
    allowed = {n for edge in report["evidence"][module].values() for n in edge["lines"]}
    allowed.update(s["line"] for s in report["symbols"][module])
    if line not in allowed:
        raise HTTPException(404)
    path = (root / report["files"][module]).resolve()
    if not path.is_relative_to(root):
        raise HTTPException(404)
    with (
        tokenize.open(path) if path.suffix == ".py" else path.open(encoding="utf8")
    ) as f:
        return [
            {"number": n, "text": text.rstrip()}
            for n, text in enumerate(f, 1)
            if abs(n - line) <= 2
        ]


def main():
    import argparse, uvicorn

    global root
    parser = argparse.ArgumentParser()
    parser.add_argument("root")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    root = Path(args.root).resolve()
    if not root.is_dir():
        parser.error("Select a directory")
    uvicorn.run(app, host="127.0.0.1", port=args.port)
