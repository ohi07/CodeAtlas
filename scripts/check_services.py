"""Opt-in integration checks using the bundled shop fixture only."""
import argparse
import json
import os
from pathlib import Path

from codeatlas.scan import scan
from codeatlas.services import explain, persist, preview, source_span


def check_database(report):
    from neo4j import GraphDatabase

    auth = (os.getenv("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"])
    with GraphDatabase.driver("bolt://127.0.0.1:7687", auth=auth) as driver:
        with driver.session() as session:
            snapshot = persist(report)
            try:
                row = session.run(
                    """MATCH (s:AtlasSnapshot {id:$id})
                    MATCH (a:AtlasModule {snapshot:$id})-[r:IMPORTS]->
                          (b:AtlasModule {snapshot:$id})
                    RETURN s.report AS report, collect([a.name,b.name,r.lines]) AS edges""",
                    id=snapshot,
                ).single(strict=True)
                expected = sorted([a, b, edge["lines"]]
                                  for a, targets in report["evidence"].items()
                                  for b, edge in targets.items())
                if json.loads(row["report"]) != report or sorted(row["edges"]) != expected:
                    raise RuntimeError("Snapshot or import evidence did not match")
            finally:
                session.run(
                    """MATCH (s:AtlasSnapshot {id:$id})
                    OPTIONAL MATCH (m:AtlasModule {snapshot:$id})
                    WITH s, collect(m) AS modules
                    FOREACH (m IN modules | DETACH DELETE m)
                    DELETE s""", id=snapshot,
                ).consume()
                remaining = session.run(
                    """MATCH (n) WHERE (n:AtlasSnapshot AND n.id=$id)
                       OR (n:AtlasModule AND n.snapshot=$id)
                       RETURN count(n) AS total""", id=snapshot,
                ).single(strict=True)
                if remaining["total"]:
                    raise RuntimeError("Test snapshot cleanup was incomplete")
    print("Neo4j snapshot, edges and cleanup passed")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model")
    parser.add_argument("--neo4j", action="store_true")
    args = parser.parse_args()
    if not (args.model or args.neo4j):
        parser.error("Choose --model NAME or --neo4j")
    root = Path(__file__).resolve().parents[1] / "examples" / "shop"
    report = scan(root)
    if args.model:
        context = preview(report, "checkout")
        context["span"] = source_span(root, context["file"], "1:1")
        result = explain(context, args.model)
        if "error" in result:
            raise RuntimeError(result["error"])
        expected = [{"file": "checkout.py", "line": 1, "imports": "pricing"}]
        if result["verified_imports"] != expected or result["summary_verified"] is not False:
            raise RuntimeError("Expected a source citation separate from generated prose")
        print("Ollama responded. Review this answer against checkout.py line 1.")
        print(json.dumps(result, indent=2))
    if args.neo4j:
        check_database(report)


if __name__ == "__main__":
    main()
