import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..");
const rawPath = resolve(root, "dist-client-raw/client-ui.js");
const outPath = resolve(root, "dist/client-ui.js");

const raw = readFileSync(rawPath, "utf8");
const wrapped = [
  "/* Auto-wrapped for DeepSeek Harness window.__ModuleLoader__ */",
  'window.__ModuleLoader__.load({',
  '  id: "dsh-plugin-suixinji-memory",',
  "  factory: function (require) {",
  "    var module = { exports: {} };",
  "    var exports = module.exports;",
  '    Object.defineProperty(exports, Symbol.toStringTag, { value: "Module" });',
  raw,
  "    return module.exports;",
  "  },",
  "});",
  "",
].join("\n");

mkdirSync(dirname(outPath), { recursive: true });
writeFileSync(outPath, wrapped, "utf8");
console.log(`[wrap-client] wrote ${outPath} (${wrapped.length} bytes)`);
