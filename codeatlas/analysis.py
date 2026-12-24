"""Language-independent graph operations and Python control flow."""

import ast
from collections import deque


def paths(graph, changes):
    reverse = {name: [] for name in graph}
    for name, targets in graph.items():
        for target in targets:
            reverse[target].append(name)
    queue = deque(sorted(changes))
    parent = dict.fromkeys(queue)
    while queue:
        current = queue.popleft()
        for caller in reverse[current]:
            if caller not in parent:
                parent[caller] = current
                queue.append(caller)
    return parent


def cycles(graph):
    """Iterative Kosaraju so long import chains do not exhaust the stack."""
    reverse = {n: [] for n in graph}
    for n, edges in graph.items():
        for other in edges:
            reverse[other].append(n)
    seen, order, groups = set(), [], []
    for start in graph:
        stack = [(start, False)]
        while stack:
            n, done = stack.pop()
            if done:
                order.append(n)
            elif n not in seen:
                seen.add(n)
                stack.append((n, True))
                stack.extend((m, False) for m in graph[n])
    seen.clear()
    for start in reversed(order):
        if start in seen:
            continue
        group, stack = [], [start]
        while stack:
            n = stack.pop()
            if n not in seen:
                group.append(n)
                seen.add(n)
                stack.extend(reverse[n])
        if len(group) > 1 or start in graph[start]:
            groups.append(sorted(group))
    return sorted(groups)


def flow(function):
    """Build statement blocks backwards from the continuation of each suite."""
    blocks = {}
    complexity = 1
    partial = False

    def suite(body, after, loop=None):
        nonlocal complexity, partial
        for node in reversed(body):
            key = f"{node.lineno}:{node.col_offset}"
            edges = [after]
            if isinstance(node, (ast.Return, ast.Raise)):
                edges = ["exit"]
            elif isinstance(node, ast.Break) and loop:
                edges = [loop[1]]
            elif isinstance(node, ast.Continue) and loop:
                edges = [loop[0]]
            elif isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While)):
                complexity += 1
                is_loop = not isinstance(node, ast.If)
                edges = [
                    suite(
                        node.body,
                        key if is_loop else after,
                        (key, after) if is_loop else loop,
                    ),
                    suite(node.orelse, after, loop),
                ]
            elif isinstance(
                node, (ast.Try, ast.TryStar, ast.Match, ast.With, ast.AsyncWith)
            ):
                partial = True
            blocks[key] = {"kind": type(node).__name__, "next": edges}
            after = key
        return after

    entry = suite(function.body, "exit")
    seen, stack = {"exit"}, [entry]
    while stack:
        key = stack.pop()
        if key not in seen:
            seen.add(key)
            stack.extend(blocks[key]["next"])
    return {
        "entry": entry,
        "blocks": blocks,
        "complexity": complexity,
        "partial": partial,
        "unreachable": sorted({int(k.split(":")[0]) for k in blocks.keys() - seen}),
    }


def mermaid(graph):
    ids = {name: f"n{i}" for i, name in enumerate(sorted(graph))}

    def escape(name):
        return "".join(c if c.isalnum() or c in "._/-" else f"#{ord(c)};" for c in name)

    lines = ["flowchart TD"] + [f'  {i}["{escape(n)}"]' for n, i in ids.items()]
    return "\n".join(
        lines + [f"  {ids[n]} --> {ids[m]}" for n in ids for m in graph[n]]
    )
