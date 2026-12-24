import React, { useState, useMemo } from "react";
import { createRoot } from "react-dom/client";
import { ReactFlow, Controls, Background, MarkerType } from "@xyflow/react";
import { graphlib, layout } from "@dagrejs/dagre";
import "@xyflow/react/dist/style.css";
import "./style.css";

const get = async (url) => {
  const r = await fetch(url);
  const data = await r.json();
  if (!r.ok) throw Error(data.detail || "Scan failed");
  return data;
};
function mapData(names, imports) {
  const g = new graphlib.Graph()
    .setGraph({ rankdir: "TB", ranksep: 66, nodesep: 34 })
    .setDefaultEdgeLabel(() => ({}));
  const edges = [];
  for (const id of names) g.setNode(id, { width: 200, height: 54 });
  for (const source of names)
    for (const target of imports[source])
      if (g.hasNode(target)) {
        g.setEdge(source, target);
        edges.push({
          id: JSON.stringify([source, target]),
          source,
          target,
          markerEnd: { type: MarkerType.ArrowClosed, color: "#56d9bd" },
          style: { stroke: "#56d9bd", strokeWidth: 2 },
        });
      }
  layout(g);
  return {
    edges,
    nodes: names.map((id) => {
      const { x, y } = g.node(id);
      return {
        id,
        position: { x: x - 100, y: y - 27 },
        data: { label: <span title={id}>{id}</span> },
      };
    }),
  };
}

function App({ r }) {
  const names = Object.keys(r.imports);
  const [active, select] = useState(names[0]),
    [q, search] = useState(""),
    [folder, group] = useState(""),
    [log, showLog] = useState(null);
  const dir = (n) => r.files[n].split("/").slice(0, -1).join("/") || ".";
  const visible = names.filter(
    (n) =>
      (!folder || folder === dir(n)) &&
      n.toLowerCase().includes(q.toLowerCase()),
  );
  const limited = visible.length > 120;
  const shown = limited
    ? [
        ...new Set([
          active,
          ...r.imports[active],
          ...visible.filter((n) => r.imports[n].includes(active)),
        ]),
      ].slice(0, 120)
    : visible;
  const key = JSON.stringify(shown);
  const { nodes, edges } = useMemo(() => mapData(shown, r.imports), [key]);
  function pick(n) {
    showLog(null);
    select(n);
    if (!visible.includes(n)) {
      group("");
      search("");
    }
  }
  return (
    <>
      <header>
        <b>◈ CodeAtlas</b>
        <span>
          {names.length} modules · {Object.values(r.imports).flat().length}{" "}
          dependencies · {r.cycles.length} cycles
        </span>
        <button
          onClick={() =>
            get("/history")
              .then(showLog)
              .catch((e) => showLog({ error: e.message }))
          }
        >
          History
        </button>
        <a href="/map.mmd" download="dependencies.mmd">
          Export Mermaid ↓
        </a>
      </header>
      <main>
        <aside>
          <h2>Modules</h2>
          <input
            aria-label="Find a module"
            placeholder="Find a module…"
            value={q}
            onChange={(e) => search(e.target.value)}
          />
          <select
            aria-label="Package"
            value={folder}
            onChange={(e) => group(e.target.value)}
          >
            <option value="">All packages</option>
            {[...new Set(names.map(dir))].sort().map((d) => (
              <option key={d}>{d}</option>
            ))}
          </select>
          {visible.map((n) => (
            <button
              className={n === active ? "chosen" : ""}
              key={n}
              onClick={() => pick(n)}
            >
              {n}
            </button>
          ))}
          {!visible.length && <p>No matching modules</p>}
        </aside>
        <article>
          <div className="label">
            {limited
              ? "Selected neighborhood · up to 120 nodes"
              : "Import map · " + shown.length + " modules"}
          </div>
          <ReactFlow
            key={key}
            nodes={nodes.map((n) => ({ ...n, selected: n.id === active }))}
            edges={edges}
            onNodeClick={(_, n) => pick(n.id)}
            fitView
            fitViewOptions={{ padding: 0.35, maxZoom: 1.15 }}
            nodesConnectable={false}
            nodesDraggable={false}
            colorMode="dark"
          >
            <Background color="#344358" gap={22} />
            <Controls showInteractive={false} />
          </ReactFlow>
        </article>
        <aside>
          {log ? (
            <>
              <button onClick={() => showLog(null)}>← Module details</button>
              <h2>Recent history</h2>
              {log.error || (
                <>
                  {log.commits.map((c) => (
                    <p key={c.sha}>
                      <small>
                        {c.date} · {c.sha.slice(0, 7)}
                      </small>
                      <br />
                      {c.title}
                    </p>
                  ))}
                  <h2>File changes</h2>
                  {Object.entries(log.churn).map(([f, v]) => (
                    <p key={f}>
                      {v} × {f}
                    </p>
                  ))}
                </>
              )}
            </>
          ) : (
            active && <Details key={active} n={active} r={r} pick={pick} />
          )}
          <h2>Scan notes</h2>
          {r.warnings.map((w) => (
            <p key={w}>{w}</p>
          ))}
          <details>
            <summary>Skipped files ({r.skipped.length})</summary>
            {r.skipped.map((f) => (
              <p key={f}>{f}</p>
            ))}
          </details>
          {r.cycles.map((c) => (
            <p key={c[0]}>Cycle group · {c.join(", ")}</p>
          ))}
        </aside>
      </main>
    </>
  );
}
function Details({ n, r, pick }) {
  const [snippet, set] = useState(null);
  const reverse = new Map(Object.keys(r.imports).map((x) => [x, []]));
  for (const [x, deps] of Object.entries(r.imports))
    for (const y of deps) reverse.get(y).push(x);
  const affected = new Set([n]);
  for (const x of affected) for (const y of reverse.get(x)) affected.add(y);
  affected.delete(n);
  function view(m, line) {
    get("/source?" + new URLSearchParams({ module: m, line }))
      .then((rows) => set({ rows, m, line }))
      .catch(() => set({ error: "Source unavailable" }));
  }
  return (
    <>
      <small>Selected module</small>
      <h1>{n}</h1>
      <code>{r.files[n]}</code>
      {snippet && (
        <section>
          <button onClick={() => set(null)}>Close source ×</button>
          {snippet.error || (
            <>
              <small>{r.files[snippet.m]}</small>
              <pre>
                {snippet.rows.map((row) => (
                  <div
                    className={row.number === snippet.line ? "chosen" : ""}
                    key={row.number}
                  >
                    {row.number} {row.text}
                  </div>
                ))}
              </pre>
            </>
          )}
        </section>
      )}
      {["Imports", "Imported by", "Potential impact"].map((label, i) => {
        const list = [r.imports[n], reverse.get(n), [...affected]][i];
        return (
          <section key={label}>
            <h2>
              {label} · {list.length}
            </h2>
            {list.map((x) => {
              const [from, to] = i ? [x, n] : [n, x];
              return (
                <div key={x}>
                  <button onClick={() => pick(x)}>{x}</button>
                  {i !== 2 &&
                    r.evidence[from][to].lines.map((l) => (
                      <button
                        className="line"
                        key={l}
                        onClick={() => view(from, l)}
                      >
                        {r.files[from]} · L{l}
                      </button>
                    ))}
                </div>
              );
            })}
          </section>
        );
      })}
      <h2>Definitions</h2>
      {r.symbols[n].map((s, i) => (
        <div key={i}>
          <button onClick={() => view(n, s.line)}>
            {s.name} · L{s.line}
          </button>
          {s.flow && (
            <small>
              Complexity {s.flow.complexity}
              {s.flow.partial ? " (partial)" : ""} · Unreachable lines{" "}
              {s.flow.unreachable.join(", ") || "none"}
            </small>
          )}
        </div>
      ))}
      <h2>Calls &amp; bases</h2>
      {r.links
        .filter((l) => l.module === n)
        .map((l, i) => (
          <button key={i} disabled={!l.target} onClick={() => pick(l.target)}>
            L{l.line} {l.kind} {l.name} → {l.target || l.status}
          </button>
        ))}
      <h2>Unresolved imports</h2>
      {r.unresolved
        .filter((u) => u.file === r.files[n])
        .map((u, i) => (
          <p key={i}>
            L{u.line} {u.source} {u.member} · {u.reason}
          </p>
        ))}
    </>
  );
}
const root = createRoot(document.querySelector("#root"));
get("/graph")
  .then((r) => root.render(<App r={r} />))
  .catch(() => root.render(<p>Scan failed. Check the server root.</p>));
