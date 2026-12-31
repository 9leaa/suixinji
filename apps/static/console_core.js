// 随心记 · 记忆工作台核心交互：分布式写入进度、M9 八工具问答、记忆库浏览、人物画像与四象限时间旅行
const state = {
  spaceId: "distributed_demo",
  spaces: [],
  overview: null,
  activeTrace: null,
  selectedSpanIdx: 0,
  lastAskResult: null,
  flywheel: null,
  experiments: null,
  noteFilter: "",
  memoryTypeFilter: "",
  noteModalAction: null,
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
const TOOL_LABELS = {
  search: "全文与向量搜索",
  read_source: "展开原话全文",
  search_by_time: "按时间范围查记录",
  get_related_notes: "沿关联边找来源",
  query_tasks: "查询待办清单",
  get_profile: "读取人物画像",
  get_memory_history: "追溯版本历史",
  aggregate_events: "统计去重事件次数",
};
const TYPE_META = {
  semantic: ["事实", "tag-blue"],
  preference: ["偏好", "tag-plum"],
  task: ["待办", "tag-ochre"],
  episodic: ["经历", "tag-teal"],
};

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function toast(msg) {
  const el = $("toast");
  if (!el) return;
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(window._toastTimer);
  window._toastTimer = setTimeout(() => el.classList.remove("show"), 2800);
}

async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const data = await res.json();
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : (data.detail?.reason || `请求失败 (${res.status})`));
  return data;
}

function getAgentToken() {
  try {
    const saved = sessionStorage.getItem("m9_owner_token");
    if (saved !== null) return saved;
  } catch {}
  return (typeof window !== "undefined" && window.__CONSOLE_AGENT_TOKEN__) || "";
}

function syncTokenBadge() {
  const btn = $("tokenBadgeBtn");
  if (!btn) return;
  const has = Boolean(getAgentToken());
  btn.textContent = has ? "密钥：已配置" : "密钥：未配置";
  btn.className = has ? "btn btn-sm tag-teal" : "btn btn-sm";
}

function openTokenModal() {
  $("agentTokenInput").value = getAgentToken();
  $("tokenModal").classList.remove("hidden");
  $("agentTokenInput").focus();
}

function saveAgentToken() {
  const val = $("agentTokenInput").value.trim();
  try {
    if (val) sessionStorage.setItem("m9_owner_token", val);
    else sessionStorage.removeItem("m9_owner_token");
  } catch {}
  syncTokenBadge();
  $("tokenModal").classList.add("hidden");
  toast(val ? "已保存 Agent 访问密钥（仅当前会话有效）" : "已清除密钥");
}

function clearAgentToken() {
  try { sessionStorage.setItem("m9_owner_token", ""); } catch {}
  $("agentTokenInput").value = "";
  syncTokenBadge();
  $("tokenModal").classList.add("hidden");
  toast("已清除密钥");
}

function switchTab(tab) {
  document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  ["workbench", "explorer", "tasks", "insights"].forEach((id) => {
    const el = $(`view-${id}`);
    if (el) el.classList.toggle("hidden", id !== tab);
  });
  if (tab === "explorer") loadProfile();
  if (tab === "tasks") refreshTasksWithAsOf();
  if (tab === "insights") {
    if (window.loadMemoryGraph) window.loadMemoryGraph();
    if (window.loadFlywheelStudio) window.loadFlywheelStudio();
  }
}

async function initApp() {
  syncTokenBadge();
  const spData = await api("/api/spaces");
  state.spaces = spData.spaces || [];
  if (!state.spaces.some((s) => s.space_id === "distributed_demo")) {
    state.spaces.unshift({ space_id: "distributed_demo", label: "分布式写入", notes_count: 0, memories_count: 0 });
  }
  const sel = $("spaceSelect");
  sel.innerHTML = state.spaces.map((s) => {
    const cleanLbl = s.label.includes("原话") ? s.label : `${s.label} (${s.notes_count}原话 / ${s.memories_count}卡)`;
    return `<option value="${esc(s.space_id)}">${esc(cleanLbl)}</option>`;
  }).join("");
  const preferred = state.spaces.find((s) => s.space_id === "distributed_demo") || state.spaces[0];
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
  if ($("askAnswerBox")) $("askAnswerBox").innerHTML = "";
  if ($("profileResult")) $("profileResult").innerHTML = "";
}

async function onSpaceChange() {
  state.spaceId = $("spaceSelect").value;
  state.activeTrace = null;
  clearReadResults();
  if ($("profileSubject")) $("profileSubject").value = "我";
  if ($("writeProgressBox")) $("writeProgressBox").classList.add("hidden");
  await refreshAll();
  if ($("view-explorer") && !$("view-explorer").classList.contains("hidden")) await loadProfile();
  if ($("view-tasks") && !$("view-tasks").classList.contains("hidden")) await refreshTasksWithAsOf();
  if ($("view-insights") && !$("view-insights").classList.contains("hidden") && window.loadMemoryGraph) {
    await window.loadMemoryGraph();
  }
}

async function refreshAll() {
  const sid = state.spaceId;
  const ov = await api(`/api/overview?space_id=${encodeURIComponent(sid)}`);
  if (sid !== state.spaceId) return;
  state.overview = ov;
  renderStatusStrip(ov);
  renderNonUserBanner(ov.non_user_alerts);
  renderPreferenceThemes(ov.preference_themes);
  renderPromptChips();
  renderPendingReviews(ov.notes || []);
  renderMemories(ov.memories || []);
  renderNotes(ov.notes || []);
  renderQuadrants(ov.tasks || []);
  if (window.renderTraceHistory) window.renderTraceHistory(ov.traces || []);
  if (!state.lastAskResult && !state.activeTrace) {
    if (ov.traces && ov.traces.length) {
      state.activeTrace = ov.traces[0];
      state.selectedSpanIdx = 0;
      if (window.renderWaterfallStudio) window.renderWaterfallStudio(state.activeTrace);
    } else if (window.renderWaterfallStudio) {
      window.renderWaterfallStudio(null);
    }
  }
}

function renderStatusStrip(ov) {
  const wm = ov.watermark || {};
  const eng = ov.engine || {};
  const spMeta = state.spaces.find((s) => s.space_id === state.spaceId);
  $("kpiNotes").textContent = spMeta ? spMeta.notes_count : (ov.notes || []).length;
  $("kpiMemories").textContent = spMeta ? spMeta.memories_count : (ov.memories || []).filter((m) => m.status === "active").length;
  $("kpiWatermark").textContent = `${wm.memory_watermark || 0} / ${wm.note_watermark || 0}`;
  $("kpiWatermarkSub").textContent = wm.has_memory_gap
    ? `（空洞 #${wm.memory_gap_sequence_no}）`
    : (wm.legacy_seeded ? "（历史库）" : "");
  $("kpiEmbed").textContent = eng.embed_model || "BAAI/bge-m3";
  $("kpiEmbedSub").textContent = eng.rerank_active ? `精排在线 · ${eng.rerank_model}` : `精排模型 · ${eng.rerank_model || "bge-reranker-v2-m3"}`;
  $("kpiTraces").textContent = (ov.traces || []).length;
  const dot = $("engineDot");
  if (dot) dot.className = wm.has_memory_gap ? "dot warn" : "dot live";
}

function renderPromptChips() {
  const spMeta = state.spaces.find((s) => s.space_id === state.spaceId);
  const qs = (spMeta && spMeta.sample_questions) || [];
  const box = $("promptChipsBox");
  if (!box) return;
  if (!qs.length) {
    box.innerHTML = [
      "我现在住在哪个城市？",
      "我最近有哪些未完成待办？",
      "我喝咖啡有什么偏好和例外？",
      "帮我查查之前的历史变化",
    ].map((q) => `<button class="prompt-chip" onclick="submitAsk('${esc(q)}')">${esc(q)}</button>`).join("");
    return;
  }
  box.innerHTML = qs.slice(0, 6).map((q) =>
    `<button class="prompt-chip" title="${esc(q.question)}" onclick="submitAsk(${JSON.stringify(q.question).replace(/"/g, "&quot;")})">${esc(q.question.slice(0, 24))}${q.question.length > 24 ? "…" : ""}</button>`
  ).join("");
}

function renderPendingReviews(notes) {
  const pending = notes.filter((n) => n.review_inbox_id && !n.is_forgotten);
  const panel = $("pendingReviewPanel");
  if (!panel) return;
  if (!pending.length) {
    panel.classList.add("hidden");
    return;
  }
  panel.classList.remove("hidden");
  $("pendingReviewCount").textContent = `${pending.length} 条`;
  $("pendingReviewList").innerHTML = pending.map((n) => `
    <div class="entry-card pending-review">
      <div class="row-between" style="margin-bottom:4px">
        <span class="tag tag-ochre">${esc(reviewReasons.get(n.review_reason) || "需补充明确对象或依据")}</span>
        <span class="tag tag-mono">#${n.sequence_no} · rev.${n.revision}</span>
      </div>
      <div style="font-size:13px;margin-bottom:8px">${esc(n.content)}</div>
      <button class="btn btn-primary btn-sm" onclick="openEditNoteModal('${esc(n.note_id)}')">补充修改并重试</button>
    </div>
  `).join("");
}

function setMemoryTypeFilter(t) {
  state.memoryTypeFilter = t;
  document.querySelectorAll("#memoryTypeFilter .filter-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.type === t);
  });
  if (state.overview) renderMemories(state.overview.memories || []);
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
  const tf = state.memoryTypeFilter;
  const filtered = mems.filter((m) => {
    if (tf === "evolved") {
      if (Number(m.version || 1) <= 1) return false;
    } else if (tf && m.memory_type !== tf) {
      return false;
    }
    if (kw && !(m.title + " " + m.summary).toLowerCase().includes(kw)) return false;
    return true;
  });
  $("memoriesCountPill").textContent = `${filtered.length} / ${mems.length}`;
  $("memoriesList").innerHTML = filtered.slice(0, 50).map((m) => {
    const [lbl, cls] = TYPE_META[m.memory_type] || [m.memory_type, ""];
    const hasEvo = Number(m.version || 1) > 1;
    const aliases = (m.payload && Array.isArray(m.payload.search_aliases)) ? m.payload.search_aliases : [];
    const safeId = JSON.stringify(String(m.memory_id || "")).replace(/"/g, "&quot;");
    const safeTitle = JSON.stringify(String(m.title || "")).replace(/"/g, "&quot;");
    return `
      <div class="entry-card type-${esc(m.memory_type)}" style="cursor:pointer" title="点击查看版本演化过程" onclick="openHistoryModal(${safeId}, ${safeTitle})">
        <div class="row-between" style="margin-bottom:5px">
          <div class="row" style="flex-wrap:wrap;gap:5px">
            <span class="tag ${cls}">${lbl}</span>
            <strong style="font-size:13px">${esc(m.title)}</strong>
            <span class="tag ${hasEvo ? "tag-plum" : "tag-mono"}">v${m.version}${hasEvo ? " · 已演化" : ""}</span>
            ${m.user_locked ? `<span class="tag tag-ochre">已锁定</span>` : ""}
          </div>
          <div class="row" style="flex-shrink:0">
            <button class="btn btn-sm btn-ghost" onclick="event.stopPropagation();openHistoryModal(${safeId}, ${safeTitle})">演化过程</button>
            <button class="btn btn-sm btn-ghost" onclick="event.stopPropagation();simulateCasConflict(${safeId}, ${Number(m.version || 1)})">测 CAS</button>
          </div>
        </div>
        <div style="font-size:12.5px;color:var(--ink-secondary)">${esc(m.summary)}</div>
        ${aliases.length ? `<div class="row" style="margin-top:6px;flex-wrap:wrap;gap:4px">${aliases.slice(0, 4).map((a) => `<span class="tag" style="font-size:10.5px;padding:1px 6px">别名: ${esc(a)}</span>`).join("")}</div>` : ""}
      </div>
    `;
  }).join("") || `<div class="empty-state">暂无匹配的记忆卡</div>`;
}

function renderNotes(notes) {
  const kw = state.noteFilter;
  const filtered = kw ? notes.filter((n) => (n.content || "").toLowerCase().includes(kw)) : notes;
  $("notesCountPill").textContent = `${filtered.length} / ${notes.length}`;
  $("notesList").innerHTML = filtered.slice(0, 40).map((n) => `
    <div class="entry-card ${n.review_inbox_id ? "pending-review" : ""}">
      <div class="row-between" style="margin-bottom:5px">
        <div class="row">
          <span class="tag tag-mono">#${n.sequence_no}</span>
          <span class="tag tag-mono">rev.${n.revision}</span>
          ${n.review_inbox_id ? `<span class="tag tag-ochre">待确认 · ${esc(reviewReasons.get(n.review_reason) || "未入库")}</span>` : ""}
          ${n.is_forgotten ? `<span class="tag tag-brick">已遗忘</span>` : ""}
        </div>
        <span style="font-size:11px;color:var(--ink-muted);font-family:var(--font-mono)">${esc((n.event_time || n.created_at || "").slice(0, 16).replace("T", " "))}</span>
      </div>
      <div style="font-size:13px;margin-bottom:8px;color:${n.is_forgotten ? "var(--ink-muted)" : "var(--ink)"}">${esc(n.content || "（已彻底遗忘）")}</div>
      ${n.is_forgotten ? "" : `
        <div class="row">
          <button class="btn btn-sm" onclick="openEditNoteModal('${esc(n.note_id)}')">${n.review_inbox_id ? "补充并重试" : "修订"}</button>
          <button class="btn btn-sm" onclick="openPartialForgetModal('${esc(n.note_id)}')">局部抹除</button>
          <button class="btn btn-sm btn-danger" onclick="forgetWholeNote('${esc(n.note_id)}')">彻底遗忘</button>
        </div>
      `}
    </div>
  `).join("") || `<div class="empty-state">暂无匹配的原始记录</div>`;
}

async function loadProfile() {
  const input = $("profileSubject");
  const subject = (input?.value || "").trim();
  if (!subject) return toast("请输入人物称呼");
  const epoch = ++profileEpoch;
  const res = await api("/api/profile?" + new URLSearchParams({ subject, space_id: state.spaceId }));
  if (epoch !== profileEpoch || subject !== (input?.value || "").trim()) return;
  const items = res.items || [];
  if (res.preference_themes) renderPreferenceThemes(res.preference_themes);
  $("profileResult").innerHTML = `
    <div class="profile-banner">
      <div class="row-between">
        <strong style="font-size:13.5px">${esc(subject)} 的当前画像</strong>
        <div class="row">
          <span class="tag tag-teal">${items.length} 条有效断言</span>
          ${(res.conflicts || []).length ? `<span class="tag tag-ochre">${res.conflicts.length} 组冲突未纳入</span>` : ""}
        </div>
      </div>
      <div style="margin-top:6px;font-size:13px;color:var(--ink-secondary)">${esc(res.summary || "暂无可确认的事实或偏好")}</div>
      ${items.length ? `<div class="profile-grid">
        ${items.map((m) => `
          <details class="entry-card type-${esc(m.memory_type)}">
            <summary style="cursor:pointer;font-size:12.5px;font-weight:600;display:flex;justify-content:space-between;align-items:center;gap:8px">
              <span>${m.memory_type === "preference" ? "偏好" : "事实"} · ${esc(m.title)} <span class="tag ${Number(m.version || 1) > 1 ? "tag-plum" : "tag-mono"}">v${m.version}</span></span>
              <button class="btn btn-sm btn-ghost" onclick="event.preventDefault();event.stopPropagation();openHistoryModal(${JSON.stringify(String(m.memory_id || "")).replace(/"/g, "&quot;")}, ${JSON.stringify(String(m.title || "")).replace(/"/g, "&quot;")})">演化过程</button>
            </summary>
            <div style="margin-top:8px;font-size:12px;color:var(--ink-secondary)">
              ${(m.evidences || []).map((e) => `<div class="evidence-quote">${esc(e.quote)}<div class="evidence-meta">${esc(e.note_id)} · rev.${e.note_revision}</div></div>`).join("")}
            </div>
          </details>
        `).join("")}
      </div>` : ""}
    </div>
  `;
}

function highlightCitation(handle) {
  document.querySelectorAll(".evidence-quote").forEach((el) => el.classList.remove("highlight"));
  const target = document.getElementById(`cite-${handle}`);
  if (target) {
    target.classList.add("highlight");
    target.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
}

async function submitAsk(preset) {
  const q = (preset || $("askInput").value).trim();
  if (!q) return toast("请先输入或点击一个问题");
  $("askInput").value = q;
  const token = getAgentToken();
  const headers = token
    ? { "Content-Type": "application/json", Authorization: `Bearer ${token}` }
    : { "Content-Type": "application/json" };
  const btn = $("askSubmitBtn");
  if (btn) { btn.disabled = true; btn.textContent = "检索推理中…"; }
  const epoch = ++questionEpoch;
  try {
    const data = await api("/api/ask/agent", {
      method: "POST",
      headers,
      body: JSON.stringify({ space_id: state.spaceId, question: q }),
    });
    if (epoch !== questionEpoch) return;
    state.lastAskResult = { question: q, ...data };
    renderAskResult(data);
    if (window.renderAgentTrace) window.renderAgentTrace(state.lastAskResult);
    await refreshAll();
  } catch (err) {
    toast(err.message + (err.message.includes("403") || err.message.includes("owner") ? "（请点击右上角配置密钥）" : ""));
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "提问"; }
  }
}

function renderAskResult(res) {
  const status = res.status || "insufficient";
  const ok = status === "complete" || status === "partial";
  const cites = res.citations || [];
  const claims = res.claims || [];
  const tool = res.trace?.tool;
  const turns = res.trace?.turns || [];
  const r0Ms = Number(res.trace?.retrievals?.[0]?.ms || 0);
  const toolMs = Number(res.trace?.tool_ms || 0);
  const totalMs = r0Ms + toolMs + turns.reduce((acc, t) => acc + (t.ms || 0), 0);
  const statusMap = {
    complete: ["完整有据", "tag-teal"],
    partial: ["部分有据", "tag-ochre"],
    clarify: ["需要澄清", "tag-ochre"],
    insufficient: ["证据不足", "tag-brick"],
  };
  const [statusLabel, statusCls] = statusMap[status] || ["证据不足", "tag-brick"];

  const claimsHtml = claims.length ? claims.map((c) => `
    <div class="claim-item">
      <div style="font-size:13.5px;color:var(--ink)">${esc(c.text)}</div>
      <div class="row" style="flex-shrink:0">
        ${(c.evidence || []).map((h) => `<span class="cite-pill" onclick="highlightCitation('${esc(h)}')">${esc(h)}</span>`).join("")}
      </div>
    </div>
  `).join("") : `<div class="answer-text">${esc(res.answer || "现有记录不足，无法确认。")}</div>`;

  const r0 = res.trace?.retrievals?.[0] || {};
  const bandMeta = {
    high_precision: ["精准直达", "tag-teal", "高分领跑，精简窗口减少噪音"],
    mid_expand: ["胶着放宽", "tag-ochre", "分差胶着，动态放宽并保底记忆卡"],
    low_confidence: ["低分红灯", "tag-brick", r0.catalog_hints_count ? `全员低分，已递个人短目录 ${r0.catalog_hints_count} 条助改写` : "全员低分，触发换词补查"],
    lexical_only: ["词法检索", "tag-mono", "词法 + 向量双路召回"],
  };
  const [bandLabel, bandCls, bandDesc] = bandMeta[r0.confidence_band] || ["混合检索", "tag-mono", "词法 + 向量双路召回并精排"];

  const flowHtml = `
    <div class="agent-flow">
      <div class="flow-step">
        <div class="flow-step-title"><span>1. 首轮混合检索</span><span class="tag ${bandCls}">${esc(bandLabel)} · ${(r0.top || []).length} 条</span></div>
        <div class="flow-step-body">${esc(bandDesc)}${typeof r0.top1_score === "number" ? `（最高分 ${r0.top1_score.toFixed(2)}）` : ""}</div>
      </div>
      <div class="flow-step">
        <div class="flow-step-title"><span>2. 工具补查</span><span class="tag ${tool ? "tag-plum" : ""}">${tool ? esc(TOOL_LABELS[tool] || tool) : "无需补查"}</span></div>
        <div class="flow-step-body">${tool ? `调用 ${esc(tool)} 补齐缺失证据` : "首轮证据已覆盖，直接进入核验"}</div>
      </div>
      <div class="flow-step">
        <div class="flow-step-title"><span>3. 快照核验作答</span><span class="tag tag-mono">${turns.length || 1} 轮 · ${totalMs} ms</span></div>
        <div class="flow-step-body">校验原话修订号与遗忘状态后输出</div>
      </div>
    </div>
  `;

  $("askAnswerBox").innerHTML = `
    <div class="answer-card ${esc(status)}">
      <div class="row-between">
        <div class="row">
          <span class="tag ${statusCls}">${statusLabel}</span>
          ${tool ? `<span class="tag tag-plum">补查：${esc(TOOL_LABELS[tool] || tool)}</span>` : ""}
          <span class="tag tag-mono">${totalMs} ms</span>
        </div>
        <div class="row">
          <button class="btn btn-sm btn-ghost" onclick="submitQuickFeedback('up')">👍 准确</button>
          <button class="btn btn-sm btn-danger" onclick="openFeedbackModal()">👎 标错</button>
        </div>
      </div>
      <div style="margin-top:10px">${claimsHtml}</div>
      ${!ok ? `<div style="font-size:12.5px;color:var(--brick);margin-top:4px">${esc(res.stop_reason || "未找到可引用的可靠依据")}</div>` : `
        <div style="margin-top:12px">
          <div style="font-size:12px;font-weight:700;color:var(--ink-secondary);margin-bottom:4px">原文证据引用（${cites.length} 条）</div>
          ${cites.map((n) => `<div class="evidence-quote" id="cite-${esc(n.handle || n.note_id)}"><div>${n.handle ? `<span class="cite-pill" style="margin-right:6px">${esc(n.handle)}</span>` : ""}${esc(n.quote)}</div><div class="evidence-meta">${esc(n.note_id)} · v${esc(n.revision)}${n.memory_id ? ` · 记忆卡 ${esc(n.memory_id)}` : ""}</div></div>`).join("") || `<div style="font-size:12px;color:var(--ink-muted)">无直接引用</div>`}
        </div>
      `}
      ${flowHtml}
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
      trace_id: state.lastAskResult.request_id || "",
      observed_summary: state.lastAskResult.answer || "",
    }),
  });
  toast("已记录正向反馈 👍");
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
      trace_id: state.lastAskResult.request_id || "",
      observed_summary: state.lastAskResult.answer || "",
    }),
  });
  $("feedbackModal").classList.add("hidden");
  toast("已沉淀到飞轮黄金难例库");
}

function renderWriteProgress(receipt, phase) {
  const box = $("writeProgressBox");
  if (!box) return;
  box.classList.remove("hidden");
  const stages = [
    { id: "t1", title: "1. 收件落库", desc: `#${receipt.sequence_no ?? "-"} · rev.${receipt.revision ?? 1}` },
    { id: "t2", title: "2. 双路抽取", desc: "锚定 A/B 并行" },
    { id: "t3", title: "3. 按序提交", desc: "校验修订与冲突" },
    { id: "t4", title: "4. 异步索引", desc: "向量后台补写" },
  ];
  const stateMap = {
    accepted: ["done", "active", "", ""],
    waiting: ["done", "active", "", ""],
    extract: ["done", "active", "", ""],
    ready: ["done", "done", "active", ""],
    commit: ["done", "done", "active", ""],
    completed: ["done", "done", "done", "done"],
    pending_review: ["done", "done", "warn", ""],
    failed: ["done", "fail", "fail", ""],
    superseded: ["done", "warn", "warn", ""],
  };
  const cls = stateMap[phase] || ["done", "active", "", ""];
  const label = {
    accepted: "已收到写入请求，正在排队抽取…",
    waiting: "等待空间窗口释放…",
    extract: "正在运行锚定双路大模型抽取…",
    ready: "抽取完成，等待按序号提交…",
    commit: "正在事务内校验并提交记忆…",
    completed: "记忆已入库，向量索引已异步派发",
    pending_review: `已暂停入库：${reviewReasons.get(receipt.review_reason) || "请补充明确对象后重试"}`,
    failed: "抽取或提交失败，已记录水位空洞",
    superseded: "原话已被新修订替代",
  }[phase] || phase;
  box.innerHTML = `
    <div class="row-between">
      <strong style="font-size:12.5px">写入流水线实时状态</strong>
      <span class="tag ${phase === "completed" ? "tag-teal" : phase === "pending_review" ? "tag-ochre" : phase === "failed" ? "tag-brick" : "tag-blue"}">${esc(label)}</span>
    </div>
    <div class="stepper-steps">
      ${stages.map((s, i) => `
        <div class="step-node ${cls[i]}">
          <span class="step-name">${s.title}</span>
          <span>${esc(s.desc)}</span>
        </div>
      `).join("")}
    </div>
  `;
}

async function followWrite(data) {
  const sid = state.spaceId;
  clearReadResults();
  renderWriteProgress(data, data.status || "accepted");
  toast("原文已保存，后台正在处理记忆");
  await refreshAll();
  for (let i = 0; i < 24 && sid === state.spaceId; i++) {
    await new Promise((resolve) => setTimeout(resolve, 500));
    const receipt = await api(`/api/writes/${data.inbox_id}?space_id=${encodeURIComponent(sid)}`);
    if (sid !== state.spaceId) return;
    renderWriteProgress(receipt, receipt.status);
    if (["completed", "pending_review", "failed", "superseded"].includes(receipt.status)) {
      clearReadResults();
      toast(({
        completed: "记忆已处理完成",
        pending_review: "整条暂未写入记忆，请在右侧待确认区补充后重试",
        failed: "记忆处理失败",
        superseded: "原话已更新",
      })[receipt.status]);
      return refreshAll();
    }
  }
  if (sid === state.spaceId) toast("后台仍在处理，请稍后刷新查看");
}

const pendingWrites = new Map();

async function sendNote(path, method, payload) {
  // Persist only a digest and a random request id. An intentional new write
  // after a successful receipt must get its own id, even for identical text.
  const input = JSON.stringify([path, method, payload]);
  const prev = pendingWrites.get(input);
  if (prev?.busy) return null;
  const request = { id: prev?.id || crypto.getRandomValues(new Uint32Array(4)).join("-"), busy: true };
  pendingWrites.set(input, request);
  let key;
  try {
    if (crypto.subtle) {
      const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(input));
      key = "write:" + Array.from(new Uint8Array(digest)).join(".");
      request.id = sessionStorage.getItem(key) || request.id;
      sessionStorage.setItem(key, request.id);
    }
    const data = await api(path, { method, body: JSON.stringify({ ...payload, idempotency_key: request.id }) });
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
    space_id: state.spaceId,
    content,
    event_time: $("noteEventTime").value.trim(),
  });
  if (!data) return;
  if ($("noteInput").value.trim() === content) $("noteInput").value = "";
  return followWrite(data);
}

function openEditNoteModal(noteId) {
  const note = (state.overview?.notes || []).find((n) => n.note_id === noteId);
  if (!note) return;
  state.noteModalAction = { mode: "edit", note };
  const review = Boolean(note.review_inbox_id);
  $("noteActionTitle").textContent = review ? "补充并重试待确认原话" : "修订原话";
  $("noteActionDesc").textContent = review
    ? "请把指代对象或操作写清楚，保留其他要记录的信息，确认后会重新抽取整条原话。"
    : "保存后将递增原话修订号，自动级联失效旧记忆卡并重新抽取。";
  $("noteActionOriginal").classList.add("hidden");
  $("noteActionInput").value = note.content || "";
  $("noteActionInput").placeholder = "输入修订后的原话内容";
  $("noteActionHint").textContent = `note_id: ${note.note_id} · rev.${note.revision}`;
  $("noteActionSubmit").textContent = review ? "保存并重试" : "保存修订";
  $("noteActionModal").classList.remove("hidden");
  $("noteActionInput").focus();
}

function openPartialForgetModal(noteId) {
  const note = (state.overview?.notes || []).find((n) => n.note_id === noteId);
  if (!note) return;
  state.noteModalAction = { mode: "partial_forget", note };
  $("noteActionTitle").textContent = "局部抹除敏感或错误片段";
  $("noteActionDesc").textContent = "输入原话中需要抹除的连续文字，同句中未受影响的其他记忆会被保留。";
  $("noteActionOriginal").textContent = note.content || "";
  $("noteActionOriginal").classList.remove("hidden");
  $("noteActionInput").value = "";
  $("noteActionInput").placeholder = "逐字粘贴要抹除的片段…";
  $("noteActionHint").textContent = "抹除后对应片段将替换为 [REDACTED]";
  $("noteActionSubmit").textContent = "确认局部抹除";
  $("noteActionModal").classList.remove("hidden");
  $("noteActionInput").focus();
}

async function confirmNoteAction() {
  const act = state.noteModalAction;
  if (!act) return;
  const val = $("noteActionInput").value.trim();
  if (!val) return toast("请输入内容");
  $("noteActionModal").classList.add("hidden");
  if (act.mode === "edit") {
    const note = act.note;
    if (!note.review_inbox_id && val === note.content) return toast("内容未发生变化");
    const data = await sendNote(`/api/notes/${note.note_id}`, "PUT", {
      space_id: state.spaceId,
      new_content: val,
      re_extract: true,
      review_inbox_id: note.review_inbox_id || "",
    });
    if (data) return followWrite(data);
  } else if (act.mode === "partial_forget") {
    const data = await api(`/api/notes/${act.note.note_id}/forget`, {
      method: "POST",
      body: JSON.stringify({ space_id: state.spaceId, span_to_forget: val }),
    });
    if (data.inbox_id) return followWrite(data);
    state.activeTrace = data.trace;
    if (window.renderWaterfallStudio) window.renderWaterfallStudio(data.trace);
    clearReadResults();
    toast("已移除指定片段，相关向量已同步清理");
    await refreshAll();
  }
}

async function forgetWholeNote(noteId) {
  const data = await api(`/api/notes/${noteId}/forget`, {
    method: "POST",
    body: JSON.stringify({ space_id: state.spaceId, span_to_forget: "" }),
  });
  state.activeTrace = data.trace;
  if (window.renderWaterfallStudio) window.renderWaterfallStudio(data.trace);
  clearReadResults();
  toast("原话已彻底遗忘，仅有其他来源支持的记忆会保留");
  await refreshAll();
}

async function simulateCasConflict(memId, ver) {
  try {
    await api(`/api/memories/${memId}/manual`, {
      method: "POST",
      body: JSON.stringify({
        space_id: state.spaceId,
        expected_version: Math.max(0, ver - 1),
        summary: "过期并发写入测试",
      }),
    });
  } catch (err) {
    toast(`CAS 乐观锁已拦截 (409)：${err.message}`);
    await refreshAll();
  }
}

async function openHistoryModal(memId, title) {
  if (!memId) return toast("缺少记忆卡 ID");
  try {
    const data = await api(`/api/memories/${encodeURIComponent(memId)}/history?space_id=${encodeURIComponent(state.spaceId)}`);
    const versions = data.versions || [];
    $("modalTitle").textContent = `演化过程 · ${title || memId}`;
    const chain = versions.length
      ? `<div class="entry-card" style="background:var(--surface-subtle);margin-bottom:10px;padding:8px 12px;font-size:12px">
          <strong>演化链（共 ${versions.length} 个版本）：</strong>
          ${versions.map((v) => `<span class="tag ${v.version === versions[versions.length - 1].version ? "tag-teal" : "tag-mono"}">v${v.version}</span>`).join(" → ")}
          <span style="color:var(--ink-muted);margin-left:8px;font-family:var(--font-mono)">${esc(memId)}</span>
        </div>`
      : "";
    $("modalBody").innerHTML = chain + (versions.map((v, idx) => {
      const p = v.payload || {};
      const prev = idx > 0 ? versions[idx - 1] : null;
      const prevP = (prev && prev.payload) || {};
      const diffs = [];
      if (prev) {
        if (prev.summary !== v.summary) diffs.push("内容已更新");
        if ((prevP.task_status || "") !== (p.task_status || "") || (prevP.close_reason || "") !== (p.close_reason || "")) {
          diffs.push(`状态：${prevP.close_reason || prevP.task_status || "-"} → ${p.close_reason || p.task_status || "-"}`);
        }
        if ((prevP.due_at || "") !== (p.due_at || "")) {
          diffs.push(`截止：${String(prevP.due_at || "无").slice(0, 16)} → ${String(p.due_at || "无").slice(0, 16)}`);
        }
        const prevB = (prevP.blockers || []).join("、");
        const curB = (p.blockers || []).join("、");
        if (prevB !== curB) diffs.push(`阻塞：${prevB || "无"} → ${curB || "已解除"}`);
      }
      const evs = v.evidences || [];
      const aliases = Array.isArray(p.search_aliases) ? p.search_aliases : [];
      const notes = Array.isArray(p.progress_notes) ? p.progress_notes : [];
      const isLatest = idx === versions.length - 1;
      return `
        <div class="entry-card" style="${isLatest ? "border-color:var(--teal-border)" : ""}">
          <div class="row-between" style="flex-wrap:wrap;gap:6px">
            <div class="row" style="gap:5px">
              <span class="tag ${isLatest ? "tag-teal" : "tag-plum"} tag-mono">v${v.version}${isLatest ? " · 当前版" : ""} · ${esc(v.status || "active")}</span>
              ${p.task_status ? `<span class="tag">${esc(p.close_reason || p.task_status)}</span>` : ""}
              ${p.due_at ? `<span class="tag tag-ochre">截止 ${esc(String(p.due_at).slice(0, 16))}</span>` : ""}
            </div>
            <span style="font-size:11px;color:var(--ink-muted);font-family:var(--font-mono)">发生 ${esc((v.event_time || v.created_at || "").slice(0, 19).replace("T", " "))}</span>
          </div>
          <div style="margin-top:8px;font-size:13px;color:var(--ink)">${esc(v.summary || v.title || "")}</div>
          ${diffs.length ? `<div style="margin-top:6px;font-size:12px;color:var(--teal)">较 v${prev.version} 变化：${esc(diffs.join(" ｜ "))}</div>` : ""}
          ${notes.length ? `<div style="margin-top:4px;font-size:12px;color:var(--ink-secondary)">进展备注：${esc(notes.join("；"))}</div>` : ""}
          ${(p.blockers || []).length ? `<div style="margin-top:4px;font-size:12px;color:var(--brick)">阻塞点：${esc(p.blockers.join("；"))}</div>` : ""}
          <div style="margin-top:5px;font-size:11.5px;color:var(--ink-muted)">演进原因：${esc(v.change_reason || "初始抽取")}</div>
          ${evs.length ? `<div style="margin-top:8px">${evs.map((e) => `<div class="evidence-quote" style="margin:4px 0;padding:6px 8px"><div>${esc(e.quote || "")}</div><div class="evidence-meta">${esc(e.note_id || "")} · rev.${esc(e.note_revision || 1)}</div></div>`).join("")}</div>` : ""}
          ${aliases.length ? `<div class="row" style="margin-top:6px;flex-wrap:wrap;gap:4px">${aliases.map((a) => `<span class="tag" style="font-size:10.5px">检索别名: ${esc(a)}</span>`).join("")}</div>` : ""}
        </div>
      `;
    }).join("") || `<div class="empty-state">暂无历史版本快照</div>`);
    $("historyModal").classList.remove("hidden");
  } catch (err) {
    toast(`加载演化过程失败：${err.message}`);
  }
}

function renderQuadrants(tasks) {
  const quads = { Q1: [], Q2: [], Q3: [], Q4: [] };
  tasks.forEach((t) => {
    const raw = String((t.payload && t.payload.quadrant) || "Q4").toUpperCase();
    const q = raw.startsWith("Q1") ? "Q1" : raw.startsWith("Q2") ? "Q2" : raw.startsWith("Q3") ? "Q3" : "Q4";
    quads[q].push(t);
  });
  const meta = {
    Q1: ["Q1 紧急且重要 · 立刻处理", "tag-brick", "q1"],
    Q2: ["Q2 重要不紧急 · 计划推进", "tag-blue", "q2"],
    Q3: ["Q3 紧急不重要 · 委派跟进", "tag-ochre", "q3"],
    Q4: ["Q4 不急不重要 · 观察暂缓", "", "q4"],
  };
  $("quadrantsGrid").innerHTML = Object.entries(quads).map(([code, items]) => `
    <div class="quad-box ${meta[code][2]}">
      <h4><span>${meta[code][0]}</span><span class="tag ${meta[code][1]}">${items.length} 条</span></h4>
      <div class="stack scroll-col" style="max-height:300px">
        ${items.length ? items.map((t) => {
          const st = t.payload.task_status;
          const cr = t.payload.close_reason || "";
          const stLabel = st === "done" ? (cr === "cancelled" ? "已取消" : "已完成") : "待办";
          const stCls = st === "done" ? (cr === "cancelled" ? "" : "tag-teal") : "tag-blue";
          const assignee = String(t.payload.assignee || "self");
          const isOther = assignee && !["self", "user", "owner", "我", "本人"].includes(assignee.toLowerCase());
          const safeId = JSON.stringify(String(t.memory_id || t.id || "")).replace(/"/g, "&quot;");
          const safeTitle = JSON.stringify(String(t.title || "")).replace(/"/g, "&quot;");
          const hasEvo = Number(t.version || 1) > 1;
          return `
          <div class="entry-card" style="cursor:pointer" title="点击查看任务演化过程" onclick="openHistoryModal(${safeId}, ${safeTitle})">
            <div class="row-between">
              <strong style="font-size:13px">${esc(t.title)}</strong>
              <div class="row" style="flex-wrap:wrap;gap:4px">
                <span class="tag ${hasEvo ? "tag-plum" : "tag-mono"}">v${t.version || 1}${hasEvo ? " · 演化" : ""}</span>
                ${isOther ? `<span class="tag tag-ochre">负责人：${esc(assignee)}</span>` : ""}
                ${t.payload.is_overdue ? `<span class="tag tag-brick">已逾期</span>` : ""}
                ${t.user_locked ? `<span class="tag tag-ochre">锁定</span>` : ""}
                <span class="tag ${stCls}">${stLabel}</span>
              </div>
            </div>
            <div style="font-size:12px;color:var(--ink-secondary);margin-top:4px">${esc(t.summary)}</div>
            ${t.payload.due_at ? `<div style="font-size:11.5px;color:${t.payload.is_overdue ? "var(--brick)" : "var(--ochre)"};margin-top:4px;font-family:var(--font-mono)">截止 ${esc(String(t.payload.due_at).slice(0, 16))} · 优先级 ${t.payload.priority_score}</div>` : ""}
          </div>`;
        }).join("") : `<div class="empty-state" style="padding:18px">当前象限为空</div>`}
      </div>
    </div>
  `).join("");
}

function shiftAsOfDays(days) {
  const input = $("asOfDateInput");
  if (!days) {
    input.value = "";
  } else {
    const dt = new Date(Date.now() + days * 86400 * 1000);
    input.value = dt.toISOString().slice(0, 10);
  }
  refreshTasksWithAsOf();
}

function renderNonUserBanner(alerts) {
  const banner = $("nonUserBanner");
  if (!banner) return;
  const items = (alerts && alerts.items) || [];
  const count = alerts ? (alerts.pending_count || items.length) : 0;
  if (!count) {
    banner.classList.add("hidden");
    return;
  }
  banner.classList.remove("hidden");
  const sample = items.slice(0, 2).map((x) => `「${(x.quotes && x.quotes[0]) || x.title}」`).join("、");
  const sumEl = $("nonUserSummary");
  if (sumEl) {
    sumEl.textContent = `发现 ${count} 条非本人信息（如 ${sample}${count > 2 ? " 等" : ""}），已自动与个人画像隔离，可按需一键删除以保持记忆纯净。`;
  }
  const list = $("nonUserList");
  if (!list) return;
  list.innerHTML = items.slice(0, 30).map((it) => `
    <div class="entry-card" style="padding:10px 12px;background:#fff">
      <div class="row-between" style="gap:10px;align-items:flex-start">
        <div style="flex:1;min-width:0">
          <div class="row" style="margin-bottom:4px">
            <span class="tag tag-ochre">主体：${esc(it.subject_label || "他人")}</span>
            <span class="tag">${esc((TYPE_META[it.memory_type] || [it.memory_type])[0])}</span>
            <strong style="font-size:13px">${esc(it.title)}</strong>
          </div>
          <div style="font-size:12.5px;color:var(--ink-secondary)">${esc((it.quotes && it.quotes[0]) || it.summary)}</div>
          <div style="font-size:11.5px;color:var(--ink-muted);margin-top:3px">${esc(it.reason || "")}</div>
        </div>
        <div class="row" style="flex-shrink:0">
          <button class="btn btn-sm btn-danger" onclick="resolveNonUserMemory('${esc(it.memory_id)}', 'delete')">删除</button>
          <button class="btn btn-sm" onclick="resolveNonUserMemory('${esc(it.memory_id)}', 'keep')">保留（归入他人）</button>
        </div>
      </div>
    </div>
  `).join("") + (items.length > 30 ? `<div style="font-size:12px;color:var(--ink-muted);text-align:center">仅展示前 30 条，共 ${items.length} 条</div>` : "");
}

function toggleNonUserList() {
  const list = $("nonUserList");
  const btn = $("nonUserToggleBtn");
  if (!list) return;
  const open = list.classList.toggle("hidden") === false;
  if (btn) btn.textContent = open ? "收起列表" : "查看与清理";
}

async function resolveNonUserMemory(memoryId, action) {
  const data = await api(`/api/non-user-memories/${encodeURIComponent(memoryId)}/resolve`, {
    method: "POST",
    body: JSON.stringify({ space_id: state.spaceId, action }),
  });
  if (data.trace) {
    state.activeTrace = data.trace;
    if (window.renderWaterfallStudio) window.renderWaterfallStudio(data.trace);
  }
  toast(action === "delete" ? "已彻底清理该非本人信息" : "已确认保留（归入他人信息，不再提醒）");
  await refreshAll();
  if ($("view-explorer") && !$("view-explorer").classList.contains("hidden")) await loadProfile();
}

function renderPreferenceThemes(proj) {
  const box = $("preferenceThemesBox");
  if (!box) return;
  if (!proj || !proj.active_count) {
    box.innerHTML = "";
    return;
  }
  const themes = proj.themes || [];
  const threshold = proj.threshold || 10;
  const dynCount = (proj.dynamic_themes || []).length;
  const badge = proj.fresh
    ? `<span class="tag tag-teal">已整理 · ${themes.length} 个主题${dynCount ? `（动态新增 ${dynCount} 个）` : ""}</span>`
    : (proj.needs_consolidation
      ? `<span class="tag tag-ochre">超过 ${threshold} 条待整理</span>`
      : `<span class="tag">共 ${proj.active_count} 条（超过 ${threshold} 条自动整理）</span>`);

  box.innerHTML = `
    <div class="profile-banner" style="background:rgba(255,255,255,.72)">
      <div class="row-between" style="margin-bottom:8px;flex-wrap:wrap;gap:8px">
        <div class="row">
          <strong style="font-size:13.5px">个人偏好主题集合</strong>
          ${badge}
        </div>
        <div class="row">
          <span style="font-size:11.5px;color:var(--ink-muted)">预设：${esc((proj.preset_themes || []).join(" / "))} · 支持动态增类</span>
          <button id="consolidatePrefsBtn" class="btn btn-sm" onclick="triggerPreferenceConsolidation()">立即整理偏好</button>
        </div>
      </div>
      ${themes.length ? `
        <div class="profile-grid">
          ${themes.map((th) => `
            <div class="entry-card type-preference" style="padding:10px 12px">
              <div class="row-between" style="margin-bottom:6px">
                <div class="row">
                  <strong style="font-size:13px">${esc(th.theme)}</strong>
                  <span class="tag ${th.is_dynamic ? "tag-teal" : ""}">${th.is_dynamic ? "动态新增" : "预设"}</span>
                </div>
                <span class="tag tag-mono">${th.count || (th.items || []).length} 条</span>
              </div>
              <ul style="margin:0;padding-left:16px;font-size:12.5px;color:var(--ink-secondary);line-height:1.55">
                ${(th.items || []).map((it) => {
                  const mid = (it.memory_ids && it.memory_ids[0]) || "";
                  if (!mid) return `<li>${esc(it.summary)}</li>`;
                  const sid = JSON.stringify(String(mid)).replace(/"/g, "&quot;");
                  const stitle = JSON.stringify(String(it.summary || "").slice(0, 28)).replace(/"/g, "&quot;");
                  return `<li style="cursor:pointer" title="点击查看演化过程" onclick="openHistoryModal(${sid}, ${stitle})">${esc(it.summary)} <span style="font-size:11px;color:var(--teal)">[演化]</span></li>`;
                }).join("")}
              </ul>
            </div>
          `).join("")}
        </div>
      ` : `<div style="font-size:12.5px;color:var(--ink-muted)">当前有 ${proj.active_count} 条有效偏好。超过 ${threshold} 条后系统会自动按主题归类（保留全部前提条件与例外），也可以点击右上角「立即整理偏好」马上生成。</div>`}
    </div>
  `;
}

async function triggerPreferenceConsolidation() {
  const btn = $("consolidatePrefsBtn");
  if (btn) { btn.disabled = true; btn.textContent = "正在归类整理…"; }
  try {
    const data = await api("/api/profile/preferences/consolidate", {
      method: "POST",
      body: JSON.stringify({ space_id: state.spaceId, force: true }),
    });
    renderPreferenceThemes(data);
    if (data.trace) {
      state.activeTrace = data.trace;
      if (window.renderWaterfallStudio) window.renderWaterfallStudio(data.trace);
    }
    toast(`偏好整理完成：${data.active_count} 条偏好归为 ${(data.themes || []).length} 个主题`);
    await refreshAll();
  } catch (err) {
    toast(`偏好整理失败：${err.message}`);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "立即整理偏好"; }
  }
}

async function refreshTasksWithAsOf() {
  const asOf = ($("asOfDateInput")?.value || "").trim();
  const q = asOf ? `&as_of=${encodeURIComponent(asOf + "T12:00:00+08:00")}` : "";
  const data = await api(`/api/tasks?space_id=${encodeURIComponent(state.spaceId)}&task_status=all${q}`);
  renderQuadrants(data.tasks || []);
  $("asOfHint").textContent = asOf ? `当前模拟日期 ${asOf}：临近截止任务已实时重算象限与优先级` : "按当前北京时间实时计算优先级，临近截止日期的任务会自动升舱到 Q1";
}
