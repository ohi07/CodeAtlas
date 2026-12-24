"""Extract per-file facts without executing the checkout."""

import ast
from functools import lru_cache

from .analysis import flow


def python(data):
    facts = {"refs": [], "symbols": [], "uses": []}

    class Visitor(ast.NodeVisitor):
        scope = ""

        def visit_Import(self, node):
            for a in node.names:
                facts["refs"].append([a.name, "", a.asname or a.name, node.lineno])

        def visit_ImportFrom(self, node):
            for a in node.names:
                facts["refs"].append(
                    [
                        "." * node.level + (node.module or ""),
                        a.name,
                        a.asname or a.name,
                        node.lineno,
                    ]
                )

        def visit_Call(self, node):
            self.use(node.func, "call")
            self.generic_visit(node)

        def use(self, node, kind):
            if isinstance(node, (ast.Name, ast.Attribute)):
                facts["uses"].append([self.scope, kind, ast.unparse(node), node.lineno])

        def visit_FunctionDef(self, node):
            old = self.scope
            self.scope = (old + "." + node.name).strip(".")
            cls = isinstance(node, ast.ClassDef)
            item = {
                "name": self.scope,
                "kind": "class" if cls else "function",
                "line": node.lineno,
                "end": node.end_lineno,
            }
            if cls:
                for base in node.bases:
                    self.use(base, "extends")
            else:
                item["flow"] = flow(node)
            facts["symbols"].append(item)
            self.generic_visit(node)
            self.scope = old

        visit_ClassDef = visit_AsyncFunctionDef = visit_FunctionDef

    Visitor().visit(ast.parse(data))
    return facts


@lru_cache
def grammar(ext):
    from tree_sitter import Language

    if ext in (".js", ".jsx", ".mjs", ".cjs"):
        from tree_sitter_javascript import language
    elif ext == ".tsx":
        from tree_sitter_typescript import language_tsx as language
    else:
        from tree_sitter_typescript import language_typescript as language
    return Language(language())


def javascript(data, ext):
    from tree_sitter import Parser

    tree = Parser(grammar(ext)).parse(data)
    if tree.root_node.has_error:
        raise SyntaxError("invalid syntax")
    facts = {"refs": [], "symbols": [], "uses": []}

    def text(n):
        return n.text.decode() if n else ""

    def visit(n, scope=""):
        kind = n.type
        field = n.child_by_field_name
        line = n.start_point.row + 1
        if kind in ("import_statement", "export_statement") and field("source"):
            source = text(field("source"))[1:-1]
            facts["refs"].append([source, "", "", line])
            for clause in n.named_children:
                if clause.type != "import_clause":
                    continue
                for binding in clause.named_children:
                    if binding.type == "named_imports":
                        for a in binding.named_children:
                            name = text(a.child_by_field_name("name"))
                            facts["refs"].append(
                                [
                                    source,
                                    name,
                                    text(a.child_by_field_name("alias")) or name,
                                    line,
                                ]
                            )
                    elif binding.type == "namespace_import":
                        facts["refs"].append(
                            [source, "", text(binding.named_children[-1]), line]
                        )
                    elif binding.type == "identifier":
                        facts["refs"].append([source, "default", text(binding), line])
            return
        if kind in (
            "function_declaration",
            "method_definition",
            "class_declaration",
        ) or (
            kind == "variable_declarator"
            and field("value")
            and field("value").type in ("arrow_function", "function_expression")
        ):
            scope = (scope + "." + text(field("name"))).strip(".")
            default = n.parent.type == "export_statement" and any(
                c.type == "default" for c in n.parent.children
            )
            facts["symbols"].append(
                {
                    "name": scope,
                    "kind": "class" if kind == "class_declaration" else "function",
                    "line": line,
                    "end": n.end_point.row + 1,
                    "default": default,
                }
            )
        if kind == "class_heritage":
            base = n.named_children[0]
            facts["uses"].append(
                [
                    scope,
                    "extends",
                    text(base.child_by_field_name("value") or base),
                    line,
                ]
            )
        if kind in ("call_expression", "new_expression"):
            name = text(field("function") or field("constructor"))
            args = field("arguments")
            if (
                name in ("require", "import")
                and args
                and args.named_children
                and args.named_children[0].type == "string"
            ):
                facts["refs"].append([text(args.named_children[0])[1:-1], "", "", line])
            else:
                facts["uses"].append([scope, "call", name, line])
        for child in n.named_children:
            visit(child, scope)

    visit(tree.root_node)
    return facts
