"""Build a directed graph of local Python imports without loading project code."""
import ast
import os
from pathlib import Path


def impact(graph, changed):
    reverse = {name: set() for name in graph}
    for name, targets in graph.items():
        for target in targets:
            reverse[target].add(name)
    seen = {changed}
    stack = [changed]
    while stack:
        for caller in reverse[stack.pop()] - seen:
            seen.add(caller)
            stack.append(caller)
    return sorted(seen - {changed})


def scan(root):
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(root)
    imports, errors = {}, []
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                         and d not in {"venv", "node_modules", "__pycache__", "target"})
        for filename in sorted(files):
            path = Path(directory) / filename
            if path.suffix != ".py" or path.is_symlink():
                continue
            rel = path.relative_to(root)
            parts = rel.with_suffix("").parts
            if parts[-1] == "__init__":
                parts = parts[:-1]
            name = ".".join(parts) or "__init__"
            try:
                tree = ast.parse(path.read_bytes())
            except (SyntaxError, ValueError, OSError, RecursionError):
                errors.append(rel.as_posix())
                continue
            targets = imports[name] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    targets.update(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    prefix = rel.parts[:-node.level] if node.level else ()
                    base = ".".join((*prefix, node.module or "")).strip(".")
                    targets.add(base)
                    targets.update(f"{base}.{a.name}".strip(".") for a in node.names)
    graph = {key: sorted((values & imports.keys()) - {key})
             for key, values in sorted(imports.items())}
    return {"schema": 1, "imports": graph, "skipped": sorted(errors)}
