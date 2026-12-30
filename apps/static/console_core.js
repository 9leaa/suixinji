// 核心工作台状态与交互：海量测试空间切换、手动测试提问、人类反馈飞轮入库、记一笔与动态四象限时间旅行
const state = {
  spaceId: "test_mega_all_domains",
  spaces: [],
  overview: null,
  activeTrace: null,
  selectedSpanIdx: 0,
  lastAskResult: null,
  flywheel: null,
  experiments: null,
  hardFilter: "all",
  noteFilter: "",
};

const $ = (id) => document.getElementById(id);
const reviewReasons = new Map(Object.entries({
  unverified_subject: "人物未核实",
  unverified_evidence: "提取的内容与原话不符",
  unverified_condition: "偏好的适用条件不清楚",
  unverified_change: "无法核实操作或改期时间",
  unmatched_retraction: "找不到对应的旧事实",
  conflicting_operations: "同一条记忆有多项冲突操作",
  user_locked: "目标记忆已锁定",
  duplicate_identity: "已有同名任务，请补充区别",
  unresolved_evidence: "缺少明确的对象或依据",
}));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
}

async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail || `请求失败 (${res.status})`);
  return data;
}

function switchTab(tab) {
  document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  ["workbench", "graph", "flywheel", "tasks"].forEach((id) => {
    const el = $(`view-${id}`);
    if (el) el.classList.toggle("hidden", id !== tab);
  });
  if (tab === "graph" && window.loadMemoryGraph) window.loadMemoryGraph();
  if (tab === "flywheel" && window.loadFlywheelStudio) window.loadFlywheelStudio();
  if (tab === "tasks") refreshTasksWithAsOf();
}

async function initApp() {
  const [spData, health] = await Promise.all([api("/api/spaces"), api("/health")]);
  state.spaces = spData.spaces || [];
  if (health.distributed && !state.spaces.some(s => s.space_id === "distributed_demo")) {
    state.spaces.unshift({space_id:"distributed_demo", label:"分布式写入", notes_count:0, memories_count:0});
  }
  const sel = $("spaceSelect");
  sel.innerHTML = state.spaces.map((s) => {
    const cleanLbl = s.label.includes("原话") ? s.label : `${s.label} (${s.notes_count}原话/${s.memories_count}卡)`;
    return `<option value="${esc(s.space_id)}">${esc(cleanLbl)}</option>`;
  }).join("");
  // Default to the richest multi-domain test space if present
  const preferred = state.spaces.find((s) => s.space_id === (health.distributed ? "distributed_demo" : "test_mega_all_domains")) || state.spaces[0];
  if (preferred) {
    state.spaceId = preferred.space_id;
    sel.value = state.spaceId;
  }
  await refreshAll();
}

let questionEpoch = 0, profileEpoch = 0;
function clearReadResults() {
  questionEpoch++;
  profileEpoch++;
  state.lastAskResult = null;
  $("askAnswerBox").innerHTML = "";
  $("profileResult").innerHTML = "";
}

async function onSpaceChange() {
  state.spaceId = $("spaceSelect").value;
  state.activeTrace = null;
  clearReadResults();
  $("profileSubject").value = "我";
  await refreshAll();
  if (!$("view-graph").classList.contains("hidden") && window.loadMemoryGraph) window.loadMemoryGraph();
  if (!$("view-tasks").classList.contains("hidden")) await refreshTasksWithAsOf();
}

async function refreshAll() {
  const sid = state.spaceId;
  const ov = await api(`/api/overview?space_id=${encodeURIComponent(sid)}`);
  if (sid !== state.spaceId) return;
  state.overview = ov;
  renderHeaderKPIs(ov);
  renderPromptChips();
  renderNotes(ov.notes || []);
  renderMemories(ov.memories || []);
  renderQuadrants(ov.tasks || []);
  if (window.renderTraceHistory) window.renderTraceHistory(ov.traces || []);
  if (!state.activeTrace && ov.traces && ov.traces.length) {
    state.activeTrace = ov.traces[0];
    state.selectedSpanIdx = Math.min(1, (state.activeTrace.stages || []).length - 1);
    if (window.renderWaterfallStudio) window.renderWaterfallStudio(state.activeTrace);
  }
}

function renderHeaderKPIs(ov) {
  const wm = ov.watermark || {};
  const eng = ov.engine || {};
  const spMeta = state.spaces.find((s) => s.space_id === state.spaceId);
  $("kpiNotes").textContent = spMeta ? spMeta.notes_count : (ov.notes || []).length;
  $("kpiMemories").textContent = spMeta ? spMeta.memories_count : (ov.memories || []).filter((m) => m.status === "active").length;
  $("kpiWatermark").textContent = `${wm.memory_watermark || 0} / ${wm.note_watermark || 0}`;
  $("kpiWatermarkSub").textContent = wm.has_memory_gap ? `存在失败空洞 #${wm.memory_gap_sequence_no}` : "已处理序号 / 已接收序号，向量异步更新";
  $("kpiEmbed").textContent = eng.embed_backend === "gpu_neural" ? "RTX 4090 · BGE-M3" : (eng.embed_backend || "离线哈希");
  $("kpiEmbedSub").textContent = eng.rerank_active ? `精排在线：${eng.rerank_model}` : "未连接精排服务";
  $("kpiTraces").textContent = (ov.traces || []).length;
}

function renderPromptChips() {
  const spMeta = state.spaces.find((s) => s.space_id === state.spaceId);
  const qs = (spMeta && spMeta.sample_questions) || [];
  const box = $("promptChipsBox");
  if (!qs.length) {
    box.innerHTML = [
      "我现在住在哪个城市？", "我以前搬家前住过哪些城市？", "我喝咖啡有什么习惯和禁忌？", "我护照号码是多少？"
    ].map((q) => `<button class="prompt-chip" onclick="submitAsk('${esc(q)}')">${esc(q)}</button>`).join("");
    return;
  }
  const tagMap = { single_fact: "事实", multi_evidence: "复合", state_history: "变迁", unanswerable: "无答案", tasks: "待办", notes_by_date: "按天" };
  box.innerHTML = qs.slice(0, 8).map((q) =>
    `<button class="prompt-chip" title="${esc(q.question)}" onclick="submitAsk(${JSON.stringify(q.question).replace(/"/g, "&quot;")})">[${tagMap[q.category] || q.category}] ${esc(q.question.slice(0, 22))}${q.question.length > 22 ? "…" : ""}</button>`
  ).join("");
}

function filterBrowserList() {
  state.noteFilter = ($("browserSearchInput")?.value || "").trim().toLowerCase();
  if (state.overview) {
    renderMemories(state.overview.memories || []);
    renderNotes(state.overview.notes || []);
  }
}

function renderMemories(mems) {
  const kw = state.noteFilter;
  const filtered = kw ? mems.filter((m) => (m.title + " " + m.summary).toLowerCase().includes(kw)) : mems;
  const typeMap = { semantic: "事实", preference: "偏好", task: "待办", episodic: "经历" };
  $("memoriesCountPill").textContent = `${filtered.length} / ${mems.length} 条`;
  $("memoriesList").innerHTML = filtered.slice(0, 35).map((m) => `
    <div class="item-box">
      <div class="row" style="justify-content:space-between;margin-bottom:3px">
        <div class="row">
          <span class="pill pill-violet">${typeMap[m.memory_type] || m.memory_type}</span>
          <strong style="font-size:12.5px">${esc(m.title)}</strong>
          <span class="pill">v${m.version}</span>
          ${m.user_locked ? `<span class="pill pill-amber">锁定</span>` : ""}
        </div>
        <div class="row">
          <button class="btn btn-sm" onclick="openHistoryModal('${esc(m.memory_id)}', '${esc(m.title)}')">历史</button>
          <button class="btn btn-sm" onclick="simulateCasConflict('${esc(m.memory_id)}', ${m.version})">CAS</button>
        </div>
      </div>
      <div style="font-size:12px;color:#334155">${esc(m.summary)}</div>
    </div>
  `).join("") || `<div style="color:var(--muted);font-size:12.5px">无匹配记忆卡</div>`;
}

function renderNotes(notes) {
  const kw = state.noteFilter;
  const filtered = kw ? notes.filter((n) => (n.content || "").toLowerCase().includes(kw)) : notes;
  $("notesCountPill").textContent = `${filtered.length} / ${notes.length} 条`;
  $("notesList").innerHTML = filtered.slice(0, 30).map((n) => `
    <div class="item-box">
      <div class="row" style="justify-content:space-between;margin-bottom:4px">
        <div class="row">
          <span class="pill pill-blue">#${n.sequence_no}</span>
          <span class="pill">rev.${n.revision}</span>
          ${n.review_inbox_id ? `<span class="pill pill-amber">待确认 · ${reviewReasons.get(n.review_reason) || "整条尚未写入记忆"}</span>` : ""}
          ${n.is_forgotten ? `<span class="pill pill-rose">已遗忘</span>` : ""}
        </div>
        <span style="font-size:11px;color:var(--muted)">${esc((n.event_time || n.created_at || "").slice(0, 16).replace("T", " "))}</span>
      </div>
      <div style="font-size:12.5px;margin-bottom:6px">${esc(n.content || "（已彻底遗忘）")}</div>
      ${n.is_forgotten ? "" : `
        <div class="row">
          <button class="btn btn-sm" onclick="promptEditNote('${esc(n.note_id)}')">${n.review_inbox_id ? "补充后重试" : "修订"}</button>
          <button class="btn btn-sm" onclick="promptPartialForget('${esc(n.note_id)}')">局部遗忘</button>
          <button class="btn btn-sm btn-danger" onclick="forgetWholeNote('${esc(n.note_id)}')">彻底遗忘</button>
        </div>
      `}
    </div>
  `).join("") || `<div style="color:var(--muted);font-size:12.5px">无匹配原话</div>`;
}

async function loadProfile() {
  const subject = $("profileSubject").value.trim();
  if (!subject) return toast("请输入人物称呼");
  const epoch = ++profileEpoch;
  const res = await api("/api/profile?" + new URLSearchParams({subject, space_id: state.spaceId}));
  if (epoch !== profileEpoch || subject !== $("profileSubject").value.trim()) return;
  $("profileResult").innerHTML = `
    <div class="card-desc">${esc(res.summary || "暂无可确认的事实或偏好")}</div>
    ${res.conflicts.length ? `<span class="pill pill-amber">${res.conflicts.length} 组信息有冲突，未纳入画像</span>` : ""}
    ${res.items.map(m => `<details class="item-box">
      <summary>${m.memory_type === "preference" ? "偏好" : "事实"} · ${esc(m.title)} · v${m.version}</summary>
      ${m.evidences.map(e => `<div>${esc(e.quote)} <small>${esc(e.note_id)} · v${e.note_revision}</small></div>`).join("")}
    </details>`).join("")}
  `;
}

async function submitAsk(preset) {
  const q = (preset || $("askInput").value).trim();
  if (!q) return toast("请先输入或点击一个测试问题");
  $("askInput").value = q;
  const enableRerank = $("askRerankToggle").checked;
  const absTh = $("askAbstainSlider").value;
  const url = `/api/ask?space_id=${encodeURIComponent(state.spaceId)}&q=${encodeURIComponent(q)}&enable_rerank=${enableRerank}&abstain_threshold=${absTh}`;
  const epoch = ++questionEpoch;
  const data = await api(url);
  if (epoch !== questionEpoch) return;
  state.lastAskResult = data;
  state.activeTrace = data.trace;
  state.selectedSpanIdx = Math.min(1, (data.trace.stages || []).length - 1);
  renderAskResult(data);
  if (window.renderWaterfallStudio) window.renderWaterfallStudio(data.trace);
  await refreshAll();
}

function renderAskResult(res) {
  const ok = res.has_sufficient_evidence;
  const cites = res.answer_citations || res.citations;
  const mems = [...(res.context.memories || []), ...(res.context.tasks || [])]
    .filter((m, i, all) => cites.memory_ids.includes(m.memory_id) && all.findIndex(t => t.memory_id === m.memory_id) === i);
  const notes = cites.sources || (res.context.notes || []).filter(n => cites.note_ids.includes(n.note_id))
    .map(n => ({note_id:n.note_id, note_revision:n.revision, quote:n.content}));
  const vers = (res.context.memory_versions || []).filter(v => cites.memory_ids.includes(v.memory_id)
    && cites.note_ids.includes(v.source_note_id));
  $("askAnswerBox").innerHTML = `
    <div class="item-box" style="border-color:${ok ? "#a7f3d0" : "#fecdd3"};background:${ok ? "#f0fdf4" : "#fff1f2"}">
      <div class="row" style="justify-content:space-between;margin-bottom:6px">
        <div class="row">
          <span class="pill ${ok ? "pill-green" : "pill-rose"}">${res.answer_status === "partial" ? "部分有依据" : ok ? "有依据" : "证据不足"}</span>
          <span class="pill pill-violet">${res.query_mode === "history" ? "历史变迁模式" : "当前状态模式"}</span>
          <span class="pill">${res.trace.total_duration_ms} ms</span>
        </div>
        <div class="row">
          <button class="btn btn-sm" onclick="submitQuickFeedback('up')">👍 准确</button>
          <button class="btn btn-sm btn-danger" onclick="openFeedbackModal()">👎 标错并入飞轮</button>
        </div>
      </div>
      <p><strong>${esc(res.answer)}</strong></p>
      ${!ok ? `<div style="font-size:12.5px;color:var(--rose)">${esc(res.abstain_reason || "未找到可靠依据")}</div>` : `
        <div style="font-size:12.5px;margin-bottom:5px"><strong>命中记忆卡（${mems.length}）：</strong>${mems.slice(0, 4).map((m) => `「${esc(m.title)}」${esc(m.summary)}`).join("；") || "无"}</div>
        <div style="font-size:12px;color:#334155"><strong>引用原话（${notes.length}）</strong>
          ${notes.map(n => `<div>${esc(n.quote)} <small>${esc(n.note_id)} · v${esc(n.note_revision)}</small></div>`).join("") || "无"}
        </div>
        ${vers.length ? `<div style="font-size:11.5px;color:var(--violet);margin-top:4px"><strong>历史版本（${vers.length}）：</strong>${vers.map((v) => `v${v.version}:${esc(v.summary.slice(0, 45))}`).join(" → ")}</div>` : ""}
      `}
    </div>
  `;
}

async function submitQuickFeedback(rating) {
  if (!state.lastAskResult) return;
  await api("/api/feedback", {
    method: "POST",
    body: JSON.stringify({
      space_id: state.spaceId,
      question: state.lastAskResult.question,
      rating,
      trace_id: state.lastAskResult.trace?.trace_id || "",
      observed_summary: state.lastAskResult.trace?.result_summary || "",
    }),
  });
  toast("已记录正向反馈至飞轮数据池 👍");
}

function openFeedbackModal() {
  if (!state.lastAskResult) return;
  $("fbQuestion").textContent = state.lastAskResult.question;
  $("fbExpected").value = "";
  $("fbNotes").value = "";
  $("feedbackModal").classList.remove("hidden");
}

async function saveNegativeFeedback() {
  if (!state.lastAskResult) return;
  await api("/api/feedback", {
    method: "POST",
    body: JSON.stringify({
      space_id: state.spaceId,
      question: state.lastAskResult.question,
      rating: "down",
      failure_type: $("fbType").value,
      expected_answer: $("fbExpected").value.trim(),
      notes: $("fbNotes").value.trim(),
      trace_id: state.lastAskResult.trace?.trace_id || "",
      observed_summary: state.lastAskResult.trace?.result_summary || "",
    }),
  });
  $("feedbackModal").classList.add("hidden");
  toast("已沉淀到飞轮黄金难例库（可在 Tab 3 数据飞轮中查看）");
}

async function followWrite(data) {
  const sid = state.spaceId;
  clearReadResults();
  toast("原文已保存，正在处理记忆");
  await refreshAll();
  for (let i = 0; i < 20 && sid === state.spaceId; i++) {
    await new Promise(resolve => setTimeout(resolve, 500));
    const receipt = await api(`/api/writes/${data.inbox_id}?space_id=${encodeURIComponent(sid)}`);
    if (sid !== state.spaceId) return;
    if (["completed", "pending_review", "failed", "superseded"].includes(receipt.status)) {
      clearReadResults();
      toast(({completed:"记忆已处理", pending_review:"整条暂未写入记忆，请在原话列表补充后重试", failed:"记忆处理失败", superseded:"原文已更新"})[receipt.status]);
      return refreshAll();
    }
  }
  if (sid === state.spaceId) toast("后台仍在处理，请稍后刷新");
}

const pendingWrites = new Map();

async function sendNote(path, method, payload) {
  // Persist only a digest and a random request id. An intentional new write
  // after a successful receipt must get its own id, even for identical text.
  const input = JSON.stringify([path, method, payload]);
  const prev = pendingWrites.get(input);
  if (prev?.busy) return null;
  const request = {id: prev?.id || crypto.getRandomValues(new Uint32Array(4)).join("-"), busy: true};
  pendingWrites.set(input, request);
  let key;
  try {
    if (crypto.subtle) {
      const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(input));
      key = "write:" + Array.from(new Uint8Array(digest)).join(".");
      request.id = sessionStorage.getItem(key) || request.id;
      sessionStorage.setItem(key, request.id);
    }
    const data = await api(path, {method, body: JSON.stringify({...payload, idempotency_key: request.id})});
    pendingWrites.delete(input);
    if (key) sessionStorage.removeItem(key);
    return data;
  } catch (error) {
    if (key) pendingWrites.delete(input);
    else request.busy = false;
    toast(error.message + "。重试相同内容会沿用本次请求编号");
    return null;
  }
}

async function submitNote() {
  const content = $("noteInput").value.trim();
  if (!content) return toast("请输入要记录的内容");
  const data = await sendNote("/api/notes", "POST", {
    space_id: state.spaceId, content, event_time: $("noteEventTime").value.trim(),
  });
  if (!data) return;
  if ($("noteInput").value.trim() === content) $("noteInput").value = "";
  if (data.inbox_id) return followWrite(data);
  clearReadResults();
  state.activeTrace = data.trace;
  state.selectedSpanIdx = 0;
  if (window.renderWaterfallStudio) window.renderWaterfallStudio(data.trace);
  toast(`写入成功 (${data.extraction_status})`);
  await refreshAll();
}

async function promptEditNote(noteId) {
  const note = state.overview.notes.find(n => n.note_id === noteId);
  const review = note.review_inbox_id;
  const next = prompt(review ? "请写清要改的对象和操作，保留其他要记录的内容。确认后会重试整条原话。" : "修改原话并重新提取记忆", note.content);
  if (!next?.trim() || (!review && next === note.content)) return;
  const data = await sendNote(`/api/notes/${noteId}`, "PUT", {
    space_id: state.spaceId, new_content: next, re_extract: true, review_inbox_id: review,
  });
  if (!data) return;
  if (data.inbox_id) return followWrite(data);
  clearReadResults();
  state.activeTrace = data.trace;
  if (window.renderWaterfallStudio) window.renderWaterfallStudio(data.trace);
  toast(`修订完成，级联失效 ${data.invalidated_memory_ids.length} 张旧卡`);
  await refreshAll();
}

async function promptPartialForget(noteId) {
  const span = prompt("输入要局部抹除的片段（同句其他记忆保留）：");
  if (!span?.trim()) return;
  const data = await api(`/api/notes/${noteId}/forget`, { method: "POST", body: JSON.stringify({ space_id: state.spaceId, span_to_forget: span }) });
  if (data.inbox_id) return followWrite(data);
  state.activeTrace = data.trace;
  if (window.renderWaterfallStudio) window.renderWaterfallStudio(data.trace);
  clearReadResults();
  toast("已移除指定内容，相关向量会重新生成");
  await refreshAll();
}

async function forgetWholeNote(noteId) {
  const data = await api(`/api/notes/${noteId}/forget`, { method: "POST", body: JSON.stringify({ space_id: state.spaceId, span_to_forget: "" }) });
  state.activeTrace = data.trace;
  if (window.renderWaterfallStudio) window.renderWaterfallStudio(data.trace);
  clearReadResults();
  toast("原话已删除，有其他来源支持的记忆会保留");
  await refreshAll();
}

async function simulateCasConflict(memId, ver) {
  try {
    await api(`/api/memories/${memId}/manual`, { method: "POST", body: JSON.stringify({ space_id: state.spaceId, expected_version: Math.max(0, ver - 1), summary: "过期并发写入测试" }) });
  } catch (err) {
    toast(`CAS 乐观锁拦截成功 (409)：${err.message}`);
    await refreshAll();
  }
}

async function openHistoryModal(memId, title) {
  const data = await api(`/api/memories/${memId}/history?space_id=${encodeURIComponent(state.spaceId)}`);
  $("modalTitle").textContent = `双时间版本演进：${title}`;
  $("modalBody").innerHTML = (data.versions || []).map((v) => `
    <div class="item-box" style="margin-bottom:8px">
      <div class="row" style="justify-content:space-between">
        <span class="pill pill-violet">v${v.version} · ${esc(v.status)}</span>
        <span style="font-size:11.5px;color:var(--muted)">${esc((v.created_at || "").slice(0, 19).replace("T", " "))}</span>
      </div>
      <div style="margin-top:5px;font-size:13px">${esc(v.summary)}</div>
      <div style="margin-top:3px;font-size:11.5px;color:var(--muted)">变更原因：${esc(v.change_reason || "初始抽取")}</div>
    </div>
  `).join("") || `<div style="color:var(--muted)">暂无历史快照</div>`;
  $("historyModal").classList.remove("hidden");
}

function renderQuadrants(tasks) {
  const quads = { Q1: [], Q2: [], Q3: [], Q4: [] };
  tasks.forEach((t) => {
    const raw = String((t.payload && t.payload.quadrant) || "Q4").toUpperCase();
    const q = raw.startsWith("Q1") ? "Q1" : raw.startsWith("Q2") ? "Q2" : raw.startsWith("Q3") ? "Q3" : "Q4";
    quads[q].push(t);
  });
  const meta = {
    Q1: ["Q1 紧急且重要 · 立刻处理", "pill-rose"],
    Q2: ["Q2 重要不紧急 · 计划推进", "pill-blue"],
    Q3: ["Q3 紧急不重要 · 委派快处", "pill-amber"],
    Q4: ["Q4 不急不重要 · 观察暂缓", "pill"],
  };
  $("quadrantsGrid").innerHTML = Object.entries(quads).map(([code, items]) => `
    <div class="quad-box">
      <h4><span>${meta[code][0]}</span><span class="pill ${meta[code][1]}">${items.length} 条</span></h4>
      <div class="list scroll-box">
        ${items.length ? items.map((t) => `
          <div class="item-box" style="padding:8px 10px">
            <div class="row" style="justify-content:space-between">
              <strong style="font-size:12.5px">${esc(t.title)}</strong>
              <div class="row">
                ${t.user_locked ? `<span class="pill pill-amber">锁定</span>` : ""}
                <span class="pill ${t.payload.task_status === "done" ? "pill-green" : "pill-blue"}">${t.payload.task_status === "done" ? "已关" : "待办"}</span>
              </div>
            </div>
            <div style="font-size:11.5px;color:var(--muted);margin-top:3px">${esc(t.summary)}</div>
            ${t.payload.due_at ? `<div style="font-size:11px;color:var(--amber);margin-top:2px">截止：${esc(String(t.payload.due_at).slice(0, 16))} · 优先级 ${t.payload.priority_score}</div>` : ""}
          </div>
        `).join("") : `<div style="font-size:12px;color:var(--muted)">当前象限为空</div>`}
      </div>
    </div>
  `).join("");
}

async function refreshTasksWithAsOf() {
  const asOf = ($("asOfDateInput")?.value || "").trim();
  const q = asOf ? `&as_of=${encodeURIComponent(asOf + "T12:00:00+08:00")}` : "";
  const data = await api(`/api/tasks?space_id=${encodeURIComponent(state.spaceId)}&task_status=all${q}`);
  renderQuadrants(data.tasks || []);
  $("asOfHint").textContent = asOf ? `已按模拟时间 ${asOf} 实时重算四象限（临期任务自动升舱）` : "当前按真实北京时间实时计算";
}
