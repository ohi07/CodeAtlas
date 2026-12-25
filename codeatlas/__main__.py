import argparse
import json
import subprocess

from .analysis import mermaid
from .history import compare, history
from .markdown import impact_report
from .scan import impact, scan
from .services import explain, persist, preview, source_span


def main():
    p = argparse.ArgumentParser(description="Map local imports and change impact")
    p.add_argument("root")
    p.add_argument("--ignore", action="append", default=[])
    p.add_argument("--cache")
    p.add_argument("--package", help="Python package name of the scan root")
    p.add_argument("--impact")
    p.add_argument("--history", action="store_true")
    p.add_argument("--compare", nargs=2, metavar=("BASE", "HEAD"))
    p.add_argument("--markdown", action="store_true", help="Render --compare as a PR summary")
    p.add_argument("--neo4j", action="store_true")
    p.add_argument("--explain", metavar="MODULE")
    p.add_argument("--model", help="Send explanation preview to local Ollama")
    p.add_argument("--mermaid", action="store_true")
    p.add_argument("--lines", metavar="START:END",
                   help="Include selected source in the preview and any model request")
    a = p.parse_args()
    if a.lines is not None and not a.explain:
        p.error("--lines requires --explain")
    if a.explain and a.mermaid:
        p.error("--mermaid cannot display explanations")
    if a.model and not a.explain:
        p.error("--model requires --explain")
    opts = {"ignore": a.ignore, "cache": a.cache, "package": a.package}
    try:
        if a.markdown:
            if not a.compare or any((a.explain, a.mermaid, a.neo4j, a.history, a.impact)):
                p.error("--markdown requires --compare BASE HEAD and no other report modes")
            print(impact_report(compare(a.root, *a.compare, **opts)))
            return
        report = scan(a.root, **opts)
        for m in [a.impact, a.explain]:
            if m and m not in report["imports"]:
                p.error("Unknown module: " + m)
        if a.impact:
            report["affected"] = impact(report["imports"], a.impact)
        if a.history:
            report["history"] = history(a.root)
        if a.compare:
            report["comparison"] = compare(a.root, *a.compare, **opts)
        if a.explain:
            context = preview(report, a.explain)
            if a.lines is not None:
                context["span"] = source_span(a.root, context["file"], a.lines)
        if a.neo4j:
            try:
                report["snapshot"] = persist(report)
            except Exception as e:
                p.error("Local Neo4j snapshot failed: " + type(e).__name__)
        if a.explain:
            report["explanation"] = explain(context, a.model) if a.model else context
    except (OSError, ValueError, OverflowError, subprocess.CalledProcessError) as e:
        p.error(str(e))
    print(mermaid(report["imports"]) if a.mermaid else json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
