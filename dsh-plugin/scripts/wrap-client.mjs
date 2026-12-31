import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..");
const rawDir = resolve(root, "dist-client-raw");
const outPath = resolve(root, "dist/client-ui.js");

const modules = [
  "theme-and-store",
  "memory-page",
  "tasks-calendar-page",
  "graph-view",
  "flywheel-view",
  "client-ui",
];
const defs = modules.map((mod) => {
  const code = readFileSync(resolve(rawDir, `${mod}.js`), "utf8");
  return `  "./${mod}": function (require, module, exports) {\n${code}\n  }`;
});

const wrapped = [
  "/* Auto-bundled for DeepSeek Harness window.__ModuleLoader__ */",
  "window.__ModuleLoader__.load({",
  '  id: "dsh-plugin-suixinji-memory",',
  "  factory: function (hostRequire) {",
  "    var __mods = {",
  defs.join(",\n"),
  "    };",
  "    var __cache = {};",
  "    function localRequire(id) {",
  '      var norm = id.replace(/\\.js$/, "");',
  "      if (__mods[norm]) {",
  "        if (!__cache[norm]) {",
  "          var m = { exports: {} };",
  "          __cache[norm] = m;",
  "          __mods[norm](localRequire, m, m.exports);",
  "        }",
  "        return __cache[norm].exports;",
  "      }",
  "      return hostRequire(id);",
  "    }",
  '    var entry = localRequire("./client-ui");',
  '    Object.defineProperty(entry, Symbol.toStringTag, { value: "Module" });',
  "    return entry;",
  "  },",
  "});",
  "",
].join("\n");

mkdirSync(dirname(outPath), { recursive: true });
writeFileSync(outPath, wrapped, "utf8");
console.log(`[wrap-client] bundled ${modules.length} modules -> ${outPath} (${wrapped.length} bytes)`);
