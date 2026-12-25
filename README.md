# CodeAtlas

Follow imports from a changed file to its callers and tests. CodeAtlas scans local Python, JavaScript and TypeScript without importing the project. The dashboard runs on your computer and includes its own JavaScript and CSS.

**1.0.0.dev1 · Development build**. This preview covers the roadmap through packaging. See [validation and limits](#validation-and-limits) before relying on a report.

## Quick start

Use Python 3.11 or newer. In the extracted project folder, create a virtual environment. These commands work in Windows PowerShell.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install ".[web,languages]"
.\.venv\Scripts\codeatlas.exe examples/shop --impact pricing
.\.venv\Scripts\codeatlas-web.exe examples/shop
```

On Linux or macOS use the following commands.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install ".[web,languages]"
codeatlas examples/shop --impact pricing
codeatlas-web examples/shop
```

Open [the local explorer](http://127.0.0.1:8000/). Select **pricing**. Its direct importer is **checkout**. Click **checkout.py · L1** to see the source. The impact panel also includes **store**, which imports checkout. Each arrow points toward the dependency.

```mermaid
flowchart LR
  store --> checkout --> pricing
```

Filter by package or module name, click a node, zoom or pan. Above 120 matches the canvas shows up to 120 modules around the current selection. Mermaid export includes the entire graph. Refresh to rescan. History requires a Git repository root. It lists up to 30 commits and counts changes per file. Merge commits may contribute no file counts.

## Analyze a checkout

The Python CLI also runs from source with only the standard library via `python -m codeatlas`. The optional languages extra enables JS, JSX, MJS, CJS, TS and TSX. The examples below assume an activated environment.

```sh
codeatlas . --ignore "codeatlas/static" --cache .atlas-cache
codeatlas examples/shop --mermaid > shop.mmd
codeatlas . --history --compare HEAD~1 HEAD --ignore "codeatlas/static"
codeatlas examples/shop --explain checkout
```

- Select the directory where imports start, such as src. If the root itself represents a Python package, supply its dotted name with `--package shop` or set CODEATLAS_PACKAGE for the server. Repeat `--ignore` for basename or root-relative shell patterns. Hidden entries, symlinks, build, dist, target, venv, node_modules and __pycache__ are skipped.
- The cache stores per-file analysis by content digest. A warm scan reads and hashes files again, parses misses and rebuilds all relationships, including deletions. Use CODEATLAS_CACHE for the server. Use a private cache per checkout. Delete it to clear stale entries and reclaim space.
- Use a repository root with Git installed for comparison. The top-level graph describes the working tree. The comparison field uses two committed revisions, detects changed definition spans and suggests tests via shortest reverse import paths. Each test includes the revision used and symbol paths when calls or inheritance can be resolved. The first module in each path is the test. The last is a changed dependency. Deleted files can still have callers in the base revision. This analysis does not execute tests.

### Java, C++, Go and Rust dependency maps

These file-level adapters work with the standard library. Select the checkout root and use root-relative paths for impact queries, for example `codeatlas . --impact src/api/mod.rs`. Evidence includes the line of each matched declaration. Compare revisions with the same CLI used for Python.

| Language | Resolved forms | Limits |
| --- | --- | --- |
| Java | Explicit class imports, static members and package wildcards using package declarations and file stems | Duplicate qualified class names are unresolved. No classpath or implicit same-package resolution |
| C++ | Quoted includes relative to the source directory, then the checkout root | No macro expansion, conditional evaluation, compiler paths or angle bracket includes |
| Go | Single, grouped and aliased imports under the root go.mod module path | Edges point to non-test package files. No build tags, replacements or nested module handling |
| Rust | External mod declarations, including pub mod, with name.rs and name/mod.rs layouts | Ambiguous layouts are unresolved. No use, path attributes or macro expansion |

These adapters match conventional declarations starting on their own lines. Complex strings and multiline declarations can produce incorrect or missing edges. Symbol-level call graphs and control flow analysis for these four languages remain future work.

### Pull request summaries

From a Git checkout, generate a Markdown report for two local revisions.

```sh
codeatlas . --compare main HEAD --markdown > impact.md
```

Use the branch point as the first revision if main has advanced. The report lists changed files and symbols, suggested tests and the paths behind each suggestion. A base revision path can explain a deleted dependency. Review the output before sharing. This command neither runs tests nor posts comments.

## Optional services

By default, `--explain MODULE` previews only the module path, import evidence and definition spans. To include code, first inspect the exact range offline. The second command sends the same selection from a fresh scan to Ollama on 127.0.0.1 port 11434. Replace MODEL_NAME with an installed offline model.

```sh
codeatlas examples/shop --explain checkout --lines 1:1
codeatlas examples/shop --explain checkout --lines 1:1 --model MODEL_NAME
```

Ranges are one-based and inclusive, with a maximum of 80 lines and 8,192 UTF-8 bytes. Omit `--lines` to keep source bodies private. Only `--model` makes a model request. Selected text appears in JSON output and may contain secrets. Review the file before sending or sharing it. The Neo4j snapshot excludes the explanation and selected text. On model failure the report keeps the evidence in `explanation.sources`. Use `explanation.verified_imports` for resolved local dependencies. Each entry cites the file and import statement line. A range filters by the first line of each statement. Missing entries do not rule out external or dynamic imports. Generated text is labeled `summary_verified: false` because models can contradict the source.

For Neo4j install `python -m pip install ".[neo4j]"`. Set NEO4J_PASSWORD in the environment and optionally NEO4J_USER. With a local server on bolt port 7687, `codeatlas examples/shop --neo4j` writes a new AtlasSnapshot and AtlasModule nodes connected by IMPORTS edges in one transaction. The snapshot ID appears in the JSON report. Each invocation creates another snapshot. Retrieve the original report using a parameterized query.

```cypher
MATCH (s:AtlasSnapshot {id: $id}) RETURN s.report
```

## Architecture and migration

The CLI and FastAPI share a scanner. Python uses the standard AST. JS and TS use Tree-sitter bindings. The independent Rust crate exposes Tree-sitter import statement and line extraction for Python, JS, TS and TSX. The Python CLI does not require a Rust build. React Flow and Dagre provide the map. HTTP routes include /graph, /map.mmd, /history and /source?module=checkout&line=1.

Schema 3 retains the schema 1 imports and skipped fields, the optional affected list and schema 2 evidence. Update strict schema checks and regenerate old reports. Python keys are dotted names. JS and TS keys are root-relative paths with extensions. New fields include files, warnings, unresolved, symbols, links and cycles. Each direct edge has a file and sorted unique one-based statement lines. Repeated imports appear once in imports. An example from the sample graph follows.

```json
{"checkout": {"pricing": {"file": "checkout.py", "lines": [1]}}}
```

Cycles are strongly connected groups. Self-imports are excluded. Python functions carry a control flow graph with single-statement blocks indexed by line and zero-based byte column. Complexity starts at one and adds one per modeled branch or loop. Unreachable lines are candidates for review. Exceptions, context managers and match statements mark the graph partial. Boolean short-circuit paths and constant conditions are not modeled. JS and TS provide symbols and links without control flow metrics.

## Validation and limits

Use trusted checkouts only. The unauthenticated local server returns source excerpts and repository metadata. Keep it on loopback. The scanner may consume substantial memory on large files, generated bundles and deeply nested syntax. Exclude generated sources. Git comparison requires temporary disk space for source snapshots. Reports and caches may include private names and paths.

Resolution is static and approximate. External or unknown imports include standard libraries. Python star imports, dynamic dispatch, scope shadowing, JS package aliases, re-exports and build-specific resolution can produce incomplete or extra links. Review ambiguous links and skipped files. Impact indicates possible dependencies.

On Linux with Python 3.12, a synthetic chain of 5,000 small Python files yielded the following single-run results with allocation tracing enabled. The benchmark excludes fixture generation. Actual repository costs depend on size, layout and disk speed.

| Scan | Seconds | Peak traced Python memory |
| --- | ---: | ---: |
| Clean | 3.097 | 14.5 MiB |
| Populate cache | 5.513 | 14.8 MiB |
| Warm | 2.393 | 18.3 MiB |
| One edit | 2.748 | 18.3 MiB |

The [preview workflow](https://github.com/ohi07/CodeAtlas/actions/runs/51678946879) passed on Linux, macOS and Windows. The [Live services workflow](.github/workflows/services.yml) starts isolated Neo4j and Ollama containers on GitHub runners. It runs on relevant changes in same-repository pull requests or manually from Actions. The Ollama job downloads Qwen2.5 0.5B and uses only the public shop fixture. The model check requires a nonempty response and a separate scanner citation for the pricing import. Review its accuracy separately. The database job verifies the stored JSON, import edges and removal of the test data. After installing the package with its Neo4j extra, run either check against a local test service.

```sh
python scripts/check_services.py --model MODEL_NAME
python scripts/check_services.py --neo4j
```

The model check sends one sample import and prints the answer for citation review. The database check writes the shop fixture, compares the stored report and edges, then removes its own snapshot and modules. Use a disposable database in case the process is interrupted.

## Development

```sh
python -m pip install ".[web,languages,neo4j]"
python -m unittest discover -s tests -v
python scripts/smoke.py
python scripts/benchmark.py 5000
cargo test --locked --manifest-path engine/Cargo.toml
cd web
npm ci
npm run build
```

Commit rebuilt assets under codeatlas/static with web changes. Build a wheel from the repository root with `python -m pip wheel . --no-deps -w dist`. CI checks the Python installation on Linux, macOS and Windows, Rust tests and the frontend build.

## Roadmap

Milestones describe intended scope. Each has a verification target before release.

| Milestone | Planned work | Verification target |
| --- | --- | --- |
| 0.1 · Import accuracy | Handle package roots, aliases and ignored paths, report unresolved imports | Every resolved edge opens its fixture source line |
| 0.2 · Interactive maps | React Flow nodes, search, zoom, package grouping, automatic architecture diagrams and Mermaid export | Navigate from a package to a file and reproduce its edges in an export |
| 0.3 · Symbols | Rust and Tree-sitter adapters for Python, JavaScript and TypeScript, function call graphs and class hierarchies | Resolve imported functions and base classes in fixtures, label ambiguous calls |
| 0.4 · Code quality | Strongly connected components for circular dependencies, basic blocks, control flow graphs, cyclomatic complexity and dead-code candidates | Distinguish a cycle from a diamond and test branches, loops and unreachable returns |
| 0.5 · History and impact | Visualize Git commits and churn, compare revisions, trace changed symbols to dependent tests | Show the dependency path behind every suggested test for a sample diff |
| 0.6 · Persistence | Optional Neo4j snapshots, content-based caching and incremental indexing | A clean scan and incremental scan produce equivalent graphs after edits and deletions |
| 0.7 · Local explanations | Opt-in Ollama summaries grounded in selected source spans, with preview and file references | Verify offline operation, source citations and graceful behavior without a model |
| 1.0 · Distribution | Package CLI and dashboard, benchmark large repositories, document resource limits and migration steps | Run installation and end-to-end smoke tests on Windows, Linux and macOS |


## Next milestones

These are development targets. The package remains a development preview.

| Target | Work | Acceptance check |
| --- | --- | --- |
| 1.1 | Live service validation | Run both container checks and review a generated citation against the shop fixture |
| 1.2 | Java, C++, Go and Rust adapters | Resolve local imports in each language and flag ambiguous symbols in fixtures |
| 1.3 | Interactive control flow | Select a Python function, follow each branch to its source and highlight unreachable statements |
| 1.4 | Pull request impact reports | Generate a Markdown summary with changed symbols, affected tests and evidence paths for a sample diff |
| 1.5 | VS Code extension | Navigate from a graph edge to the matching workspace line |
| 1.6 | Local semantic search and repository Q&A | Retrieve relevant definitions offline and cite file locations for a fixed question set |
| 2.0 | Desktop app and multiple repositories | Open two checkouts, trace a cross-project dependency and refresh one without losing the other |

## License

[MIT](LICENSE) © 2026 Abdur Rahman Ohi. See [third-party notices](codeatlas/static/NOTICE.txt).
