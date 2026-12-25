"""Render comparison results without interpreting repository names as Markdown."""


def literal(value):
    value = str(value).replace("\n", r"\n").replace("\r", r"\r")
    fence = "`"
    while fence in value:
        fence += "`"
    return f"{fence} {value} {fence}"


def impact_report(diff):
    lines = [
        "## CodeAtlas change impact", "",
        f"{literal(diff['base'][:12])} → {literal(diff['head'][:12])}", "",
        f"{len(diff['files'])} changed files · {len(diff['changed_symbols'])} changed symbols · "
        f"{len(diff['tests'])} suggested tests",
    ]
    for title, key in [("Changed files", "files"), ("Changed symbols", "changed_symbols")]:
        lines.extend(["", f"### {title}", ""])
        lines.extend([f"- {literal(name)}" for name in diff[key]] or ["None detected."])
    lines.extend(["", "### Suggested tests", "",
                  "Static suggestions only. Tests were not executed.", ""])
    if not diff["tests"]:
        lines.append("No test paths found. Check coverage manually.")
    for test, data in sorted(diff["tests"].items()):
        label = "head" if data["revision"] == diff["head"] else "base"
        lines.append(f"- {literal(test)} ({label} revision)")
        for kind, route in [("Imports", data["path"])] + [
            ("Symbols", path) for path in sorted(data["symbol_paths"])
        ]:
            lines.append(f"  - {kind} · " + " → ".join(map(literal, route)))
    return "\n".join(lines)
