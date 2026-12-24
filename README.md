# CodeAtlas

**Which parts of an application might break if you change one module?** CodeAtlas maps local imports so you can follow a dependency in either direction before editing code.

[Quick start](#quick-start) · [Architecture](#architecture) · [Roadmap](#roadmap) · [Contributing](#contributing) · [MIT](LICENSE)

**Status · Developer preview** — Python CLI, FastAPI and a small interactive import explorer. The Rust crate defines the parser interface. The roadmap below tracks the rest of the platform.

## Quick start

Use Python 3.11 or newer. The command line scanner uses only the standard library.

```sh
git clone https://github.com/ohi07/CodeAtlas.git
cd CodeAtlas
python -m codeatlas examples/shop --impact pricing
```

The sample has two import edges. Each arrow points from the importer to its dependency.

```mermaid
flowchart LR
  store --> checkout --> pricing
```

Changing `pricing` could affect `checkout` directly and `store` indirectly. The command returns both in `affected`. Changing `store` returns an empty list. Use this information to choose tests to run.

### Explore in a browser

Run these commands in a virtual environment from the project root.

```sh
python -m pip install -r requirements.txt
python -m uvicorn codeatlas.api:app --host 127.0.0.1
```

Open [the explorer](http://127.0.0.1:8000/), select **pricing** and click **checkout** to follow the relationship. [GET /graph](http://127.0.0.1:8000/graph) returns the same import map as the CLI. Refresh to rescan.

### Analyze your own checkout

Point the scanner at the directory where Python starts resolving imports. For a project using a src layout, select its src directory. In PowerShell, set the server root before starting Uvicorn.

```powershell
$env:CODEATLAS_ROOT = 'D:\Projects\MyApp\src'
python -m codeatlas "$env:CODEATLAS_ROOT"
python -m uvicorn codeatlas.api:app --host 127.0.0.1
```

The scanner parses files without importing them. Keep the unauthenticated server local and use trusted checkouts. Large or malformed files can exhaust parser resources. Reports contain module names and paths. The preview sends no code to AI services.

## Architecture

The first version uses Python's AST and an in-memory adjacency list. Schema 1 contains `imports` keyed by dotted module name and `skipped` for unreadable or invalid files. The CLI adds `affected` on request by traversing reverse edges once per reachable module.

**Planned architecture**

```mermaid
flowchart TD
  Repo[Local checkout] --> Parse[Python AST and Rust Tree-sitter adapters]
  Parse --> Index[Modules and symbols with source locations]
  Index --> Graph[Dependency graph]
  Index --> CFG[Control flow graphs]
  CFG --> Quality[Complexity and reachability]
  Graph --> Impact[Cycles and change impact]
  Graph --> DB[(Optional Neo4j)]
  Repo --> Git[Git history]
  Git --> API[FastAPI]
  Quality --> API
  Impact --> API
  DB --> API
  API --> UI[React Flow dashboard]
  API --> AI[Optional local Ollama]
```

| Path | Responsibility |
| --- | --- |
| [codeatlas](codeatlas) | Python scanner, command line and HTTP routes |
| [web](web) | Browser module picker and relationship panels |
| [engine](engine) | Rust parser trait for future language adapters |
| [examples/shop](examples/shop) | A three-module checkout for verifying impact |
| [tests](tests) | Regression tests for graph traversal and parsing |

### Reading the results

Local imports are matched by name. Third-party packages and self-edges are omitted. Conditional imports count even when a branch never runs. Dynamic imports, re-exports, implicit package initialization and ambiguous names can produce missing or extra edges. Hidden directories and common build directories are skipped. Review the skipped list before relying on the graph. Impact indicates possible dependencies, not confirmed failures.

## Roadmap

Milestones describe intended scope. Each has a verification target before release.

| Milestone | Planned work | Verification target |
| --- | --- | --- |
| 0.1 · Import accuracy | Record file and line evidence, handle package roots, aliases and ignored paths, report unresolved imports | Every resolved edge opens its fixture source line |
| 0.2 · Interactive maps | React Flow nodes, search, zoom, package grouping, automatic architecture diagrams and Mermaid export | Navigate from a package to a file and reproduce its edges in an export |
| 0.3 · Symbols | Rust and Tree-sitter adapters for Python, JavaScript and TypeScript, function call graphs and class hierarchies | Resolve imported functions and base classes in fixtures, label ambiguous calls |
| 0.4 · Code quality | Strongly connected components for circular dependencies, basic blocks, control flow graphs, cyclomatic complexity and dead-code candidates | Distinguish a cycle from a diamond and test branches, loops and unreachable returns |
| 0.5 · History and impact | Visualize Git commits and churn, compare revisions, trace changed symbols to dependent tests | Show the dependency path behind every suggested test for a sample diff |
| 0.6 · Persistence | Optional Neo4j snapshots, content-based caching and incremental indexing | A clean scan and incremental scan produce equivalent graphs after edits and deletions |
| 0.7 · Local explanations | Opt-in Ollama summaries grounded in selected source spans, with preview and file references | Verify offline operation, source citations and graceful behavior without a model |
| 1.0 · Distribution | Package CLI and dashboard, benchmark large repositories, document resource limits and migration steps | Run installation and end-to-end smoke tests on Windows, Linux and macOS |

## Contributing

Run `python -m unittest discover -s tests -v` from the repository root. The GitHub Actions workflow runs this suite on pushes and pull requests.

A good first contribution is adding source lines to import edges. Start with a small fixture containing two imports of the same module on different lines. Preserve both locations while keeping a single dependency in the graph. Include the expected output, test results and any schema changes in your pull request. Use synthetic examples when reporting bugs.

## License

[MIT](LICENSE) © 2026 Abdur Rahman Ohi
