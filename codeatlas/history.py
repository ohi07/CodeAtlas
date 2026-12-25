"""Compare committed snapshots without changing the working tree."""

import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from .analysis import paths
from .scan import EXTS, scan


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


def revision(root, ref):
    return (
        git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
        .decode()
        .strip()
    )


def history(root, limit=30):
    records = []
    counts = Counter()
    for row in (
        git(root, "log", f"-{limit}", "--format=%H%x09%cs%x09%s")
        .decode(errors="replace")
        .splitlines()
    ):
        sha, date, title = row.split("\t", 2)
        files = (
            git(
                root,
                "diff-tree",
                "--root",
                "--no-commit-id",
                "--name-only",
                "-r",
                "-z",
                sha,
            )
            .decode(errors="replace")
            .split("\0")
        )
        counts.update(filter(None, files))
        records.append({"sha": sha, "date": date, "title": title})
    return {"commits": records, "churn": dict(counts.most_common())}


def snapshot(root, sha, **opts):
    with tempfile.TemporaryDirectory() as temp:
        for entry in git(root, "ls-tree", "-rz", sha).split(b"\0"):
            if not entry:
                continue
            meta, raw = entry.split(b"\t", 1)
            mode, _kind, oid = meta.split()
            name = raw.decode()
            if mode not in (b"100644", b"100755") or (name != "go.mod" and not name.endswith((".py", *EXTS))):
                continue
            path = (Path(temp) / name).resolve()
            if not path.is_relative_to(Path(temp).resolve()):
                raise ValueError("Invalid Git path")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(git(root, "cat-file", "blob", oid.decode()))
        return scan(temp, **opts)


def compare(root, base, head="HEAD", **opts):
    base, head = revision(root, base), revision(root, head)
    changed = set(
        git(root, "diff", "--no-renames", "--name-only", "-z", base, head)
        .decode()
        .split("\0")
    )
    changed.discard("")
    tests = {}
    revisions = []
    for sha in (base, head):
        report = snapshot(root, sha, **opts)
        symbols = Counter()
        for m, file in report["files"].items():
            if file not in changed:
                continue
            blob = git(root, "show", sha + ":" + file).splitlines()
            for s in report["symbols"][m]:
                symbols[(file, s["name"], tuple(blob[s["line"] - 1 : s["end"]]))] += 1
        revisions.append((sha, report, symbols))
    before, after = (item[2] for item in revisions)
    delta = {(f, n) for f, n, _ in (before - after) + (after - before)}
    current = set(revisions[-1][1]["files"].values())
    for sha, report, _ in revisions:
        files = report["files"]
        seeds = {m for m, f in files.items() if f in changed}
        parents = paths(report["imports"], seeds)
        calls = {}
        for link in report["links"]:
            if link["status"] != "resolved":
                continue
            caller = (link["module"], link["scope"])
            target = (link["target"], link["symbol"])
            calls.setdefault(caller, []).append(target)
            calls.setdefault(target, [])
        trace = paths(calls, [k for k in calls if (files[k[0]], k[1]) in delta])
        for m in sorted(parents):
            f = Path(files[m])
            if files[m] not in current:
                continue
            if (
                "tests" in f.parts
                or f.stem.startswith("test_")
                or f.stem.endswith(("_test", ".test", ".spec"))
            ):
                chain = [m]
                while parents[chain[-1]] is not None:
                    chain.append(parents[chain[-1]])
                evidence = []
                for key in trace:
                    if key[0] != m:
                        continue
                    route = []
                    while key is not None:
                        route.append(files[key[0]] + "::" + key[1])
                        key = trace[key]
                    evidence.append(route)
                tests[files[m]] = dict(revision=sha, path=chain, symbol_paths=evidence)
    return dict(
        base=base,
        head=head,
        files=sorted(changed),
        tests=tests,
        changed_symbols=sorted(f + "::" + n for f, n in delta),
    )
