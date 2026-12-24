const fs = require("node:fs");
const lock = require("./package-lock.json");
const notices = [];
for (const [path, value] of Object.entries(lock.packages)) {
  if (!path || path.includes("esbuild") || path.endsWith("prettier")) continue;
  const base = path.endsWith("react-compiler-runtime")
    ? "node_modules/react"
    : path;
  const file = fs
    .readdirSync(base)
    .find((n) => /^licen[cs]e(\.md|\.txt)?$/i.test(n));
  if (!file) throw Error("Missing notice for " + path);
  notices.push(
    path.slice(13) +
      " " +
      value.version +
      "\n" +
      fs.readFileSync(base + "/" + file, "utf8").trimEnd(),
  );
}
fs.writeFileSync("../codeatlas/static/NOTICE.txt", notices.join("\n\n") + "\n");
