const {test} = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {runInNewContext} = require("node:vm");
const {webcrypto} = require("node:crypto");
const {join} = require("node:path");

const source = readFileSync(join(__dirname, "../apps/static/console_core.js"), "utf8");

function readPage() {
  const dom = {profileSubject: {value: "我"}, profileResult: {}, askAnswerBox: {}};
  const view = runInNewContext(source + "\n({loadProfile,clearReadResults,renderAskResult})", {
    document: {getElementById: id => dom[id]}, URLSearchParams,
    fetch: async () => ({ok: true, json: async () => ({
      summary: "<profile>", conflicts: [], items: [],
    })}),
  });
  return {dom, view};
}

test("profile results expire on a space change", async () => {
  const {dom, view} = readPage();
  const pending = view.loadProfile();
  view.clearReadResults();
  await pending;
  assert.equal(dom.profileResult.innerHTML, "");
  await view.loadProfile();
  assert.match(dom.profileResult.innerHTML, /&lt;profile&gt;/);
});

test("show only cited spans, with revisions and escaped user text", () => {
  const {dom, view} = readPage();
  view.renderAskResult({
    answer: "<answer>", has_sufficient_evidence: true,
    trace: {total_duration_ms: 5},
    answer_citations: {memory_ids: ["m"], note_ids: ["n"], sources: [
      {note_id: "n", note_revision: 3, quote: "<first>"}, {note_id: "n", note_revision: 3, quote: "second"}
    ]},
    context: {notes: [{note_id: "n", content: "unrelated"}],
      memories: [{memory_id: "other", title: "unrelated"}],
      memory_versions: [{memory_id: "m", source_note_id: "obsolete", summary: "unrelated"}]},
  });
  const markup = dom.askAnswerBox.innerHTML;
  assert.match(markup, /&lt;answer&gt;/);
  assert.match(markup, /&lt;first&gt;.*v3.*second/);
  assert.doesNotMatch(markup, /unrelated/);
});

for (const method of ["POST", "PUT"]) {
  test(method + " replays uncertain writes across refresh, not successful writes", async () => {
    const storage = new Map();
    const ids = [];
    function loadPage() {
      return runInNewContext(source + "\ntoast = () => {}; sendNote", {
        crypto: webcrypto, TextEncoder,
        sessionStorage: {
          getItem: k => storage.get(k), setItem: (k, v) => storage.set(k, v), removeItem: k => storage.delete(k),
        },
        fetch: async (path, options) => {
          ids.push(JSON.parse(options.body).idempotency_key);
          if (ids.length === 1) throw Error("response lost");
          return {ok: true, json: async () => ({inbox_id: "received"})};
        },
      });
    }
    const args = ["/api/notes" + (method === "PUT" ? "/n" : ""), method, {
      space_id: "s", [method === "PUT" ? "new_content" : "content"]: "private note",
    }];
    const send = loadPage();
    await Promise.all([send(...args), send(...args)]);
    assert.equal(ids.length, 1);
    assert.equal(storage.size, 1);
    assert.ok(!JSON.stringify([...storage]).includes("private note"));
    const retry = loadPage();
    assert.equal((await retry(...args)).inbox_id, "received");
    assert.equal(storage.size, 0);
    await retry(...args);
    assert.equal(ids[0], ids[1]);
    assert.notEqual(ids[1], ids[2]);
  });
}
