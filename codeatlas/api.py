import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from .scan import scan

app = FastAPI(title="CodeAtlas")
root = Path(os.getenv("CODEATLAS_ROOT", "examples/shop")).resolve()


@app.get("/")
def dashboard():
    return FileResponse(Path(__file__).resolve().parents[1] / "web/index.html")


@app.get("/graph")
def graph():
    return scan(root)
