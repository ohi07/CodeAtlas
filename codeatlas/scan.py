"""Scan trusted local trees. Cache parsing only, always rebuild links."""

import hashlib
import json
import os
import posixpath
from collections import defaultdict
from fnmatch import fnmatchcase
from pathlib import Path
from tempfile import NamedTemporaryFile

from .analysis import cycles, paths
from .languages import javascript, python

from .native import EXTENSIONS, NativeIndex, parse_native

JS = (".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs")
EXTS = JS + EXTENSIONS
IGNORE = {".venv", "venv", "node_modules", "__pycache__", "target", "build", "dist"}


def impact(graph, changed):
    return sorted(paths(graph, [changed]).keys() - {changed})


def parse(path, cache):
    data = path.read_bytes()
    if cache:
        key = hashlib.sha256(b"facts-v3" + path.suffix.encode() + data).hexdigest()
        entry = cache / key
        try:
            return json.loads(entry.read_text())
        except (OSError, ValueError):
            pass
    if path.suffix in EXTENSIONS:
        facts = parse_native(data, path.suffix)
    else:
        facts = python(data) if path.suffix == ".py" else javascript(data, path.suffix)
    if cache:
        with NamedTemporaryFile("w", dir=cache, delete=False) as f:
            json.dump(facts, f)
        os.replace(f.name, entry)
    return facts


def resolve(file, source, member, modules):
    if file.endswith(".py"):
        level = len(source) - len(source.lstrip("."))
        parts = modules.prefix + file.split("/")[:-1]
        if level > len(parts):
            return [], "beyond package root"
        base = (
            ".".join(parts[: len(parts) - level + 1] + [source[level:]]).strip(".")
            if level
            else source
        )
        child = base + "." + member
        matches = [x for x in (base, child) if x in modules]
        local = level or base.split(".")[0] in modules.roots
        return matches, "missing local module" if local else "external or unknown"
    if not source.startswith("."):
        return [], "external or unknown"
    base = posixpath.normpath(posixpath.join(posixpath.dirname(file), source))
    choices = (
        [base]
        + [base + suffix for suffix in JS]
        + [base + "/index" + suffix for suffix in JS]
    )
    if base.endswith(".js"):
        choices.extend([base[:-3] + ".ts", base[:-3] + ".tsx"])
    return [x for x in choices if x in modules and x.endswith(JS)][
        :1
    ], "missing local module"


class Modules(dict):
    """Indexed modules and top-level package names."""

    def __init__(self, package):
        self.prefix = package.split(".") if package else []
        if not all(x.isidentifier() for x in self.prefix):
            raise ValueError("Invalid package name")
        super().__init__()
        self.roots = set()


def scan(root, *, ignore=(), cache=None, package=None):
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(root)
    if cache:
        cache = Path(cache).resolve()
        cache.mkdir(parents=True, exist_ok=True)
    modules = Modules(package)
    files = {}
    skipped = []
    warnings = set()
    for directory, dirs, names in os.walk(root):

        def keep(name):
            path = Path(directory) / name
            rel = path.relative_to(root).as_posix()
            return not (
                name.startswith(".")
                or path.is_symlink()
                or any(fnmatchcase(rel, p) or fnmatchcase(name, p) for p in ignore)
            )

        dirs[:] = sorted(d for d in dirs if d not in IGNORE and keep(d))
        for name in sorted(names):
            path = Path(directory) / name
            if path.suffix not in (".py", *EXTS) or not keep(name):
                continue
            rel = path.relative_to(root)
            file = rel.as_posix()
            key = file
            if path.suffix == ".py":
                parts = tuple(modules.prefix) + rel.with_suffix("").parts
                key = (
                    ".".join(parts[:-1] if name == "__init__.py" else parts)
                    or "__init__"
                )
            try:
                facts = parse(path, cache)
            except ImportError:
                warnings.add("Install codeatlas-local[languages] for JS and TS")
                skipped.append(file)
                continue
            except (SyntaxError, ValueError, OSError, RecursionError):
                skipped.append(file)
                continue
            if key in modules:
                skipped.append(file)
                warnings.add("Duplicate module: " + key)
                continue
            modules[key] = facts
            files[key] = file
            if path.suffix == ".py":
                modules.roots.add(key.split(".")[0])
    native = NativeIndex(root, modules)
    graph, evidence, unresolved, links = {}, {}, [], []
    symbols = {k: f["symbols"] for k, f in modules.items()}
    index = {k: defaultdict(list) for k in modules}
    for k, items in symbols.items():
        for s in items:
            index[k][s["name"]].append(s)
            if s.get("default"):
                index[k]["default"].append(s)
    for key in sorted(modules):
        facts = modules[key]
        file = files[key]
        edges = defaultdict(set)
        aliases = defaultdict(set)
        for source, member, alias, line in facts["refs"]:
            if file.endswith(EXTENSIONS):
                targets, reason = native.resolve(file, source, modules)
            else:
                targets, reason = resolve(file, source, member, modules)
            if (
                targets
                and source
                and not source.strip(".")
                and member not in ("", "*")
                and not targets[-1].endswith("." + member)
                and member not in index[targets[-1]]
            ):
                unresolved.append(
                    dict(
                        file=file,
                        line=line,
                        source=source,
                        member=member,
                        reason="unverified package member",
                    )
                )
            if not targets and (file.endswith(".py") or not alias):
                unresolved.append(
                    {
                        "file": file,
                        "line": line,
                        "source": source,
                        "member": member,
                        "reason": reason,
                    }
                )
            for target in targets:
                if target != key:
                    edges[target].add(line)
            if targets and alias:
                target = targets[-1]
                attr = (
                    ""
                    if file.endswith(".py") and target.endswith("." + member)
                    else member
                )
                aliases[alias].add((target, attr))
        graph[key] = sorted(edges)
        evidence[key] = {
            n: {"file": file, "lines": sorted(edges[n])} for n in graph[key]
        }
        for scope, kind, name, line in facts["uses"]:
            candidates = {(key, name)}
            if "." in scope and name.startswith(("self.", "this.")):
                candidates.add(
                    (key, scope.rsplit(".", 1)[0] + "." + name.split(".", 1)[1])
                )
            parts = name.split(".")
            for i in range(1, len(parts) + 1):
                for module, attr in aliases.get(".".join(parts[:i]), ()):
                    candidates.add((module, ".".join([attr] + parts[i:]).strip(".")))
            hits = [(m, s) for m, a in sorted(candidates) for s in index[m].get(a, [])]
            link = {
                "module": key,
                "scope": scope,
                "kind": kind,
                "name": name,
                "line": line,
                "status": "ambiguous" if hits else "unknown",
            }
            if len(hits) == 1:
                m, s = hits[0]
                link.update(
                    status="resolved", target=m, symbol=s["name"], definition=s["line"]
                )
            links.append(link)
    return {
        "schema": 3,
        "imports": graph,
        "files": files,
        "evidence": evidence,
        "skipped": sorted(skipped),
        "warnings": sorted(warnings),
        "unresolved": unresolved,
        "symbols": symbols,
        "links": links,
        "cycles": cycles(graph),
    }
