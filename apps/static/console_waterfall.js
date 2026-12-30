// 执行过程审查台：统一支持 M9 八工具 Agent 推理轨迹与写入/任务系统操作轨迹
window.renderTraceHistory = function (traces) {
  const box = $("traceHistoryList");
  if (!box) return;
  if (!traces.length) {
    box.innerHTML = `<div class="empty-state" style="padding:18px">暂无操作记录，试着记一条原话或提一个问题。</div>`;
    return;
  }
  const opMap = {
    ask_agent: ["智能问答", "tag-teal"],
    consolidate_preferences: ["偏好整理", "tag-plum"],
    non_user_delete: ["清理他人信息", "tag-brick"],
    non_user_keep: ["保留他人信息", "tag-ochre"],
    forget_note: ["遗忘脱敏", "tag-brick"],
    manual_update: ["人工改卡", "tag-plum"],
    manual_update_conflict: ["CAS 拦截", "tag-brick"],
    "tool:query_tasks": ["任务查询", "tag-ochre"],
    "tool:list_notes_by_date": ["按日查原话", "tag-blue"],
  };
  box.innerHTML = traces.slice(0, 8).map((tr, i) => {
    const [lbl, cls] = opMap[tr.operation] || [tr.operation, ""];
    const active = state.activeTrace && state.activeTrace.trace_id === tr.trace_id;
    return `
      <div class="entry-card" style="cursor:pointer;padding:9px 11px;border-color:${active ? "var(--ink)" : "var(--border)"}" onclick="selectTrace(${i})">
        <div class="row-between">
          <div class="row">
            <span class="tag ${cls}">${esc(lbl)}</span>
            <span style="font-size:12px;color:var(--ink-secondary)">${esc((tr.result_summary || "").slice(0, 28))}</span>
          </div>
          <span class="tag tag-mono">${tr.total_duration_ms} ms</span>
        </div>
      </div>
    `;
  }).join("");
};

function selectTrace(idx) {
  const tr = (state.overview?.traces || [])[idx];
  if (!tr) return;
  state.activeTrace = tr;
  state.selectedSpanIdx = 0;
  window.renderWaterfallStudio(tr);
  window.renderTraceHistory(state.overview.traces || []);
}

function selectSpan(idx) {
  state.selectedSpanIdx = idx;
  if (state.activeTrace) window.renderWaterfallStudio(state.activeTrace);
}

window.renderAgentTrace = function (res) {
  const wfBox = $("waterfallList");
  const insBox = $("spanInspector");
  if (!wfBox || !insBox) return;
  const trace = res.trace || {};
  const turns = trace.turns || [];
  const retrievals = trace.retrievals || [];
  const steps = [];

  if (retrievals[0]) {
    steps.push({
      stage: "1. 首轮混合检索（BM25 + 向量 + 精排）",
      kind: "recall",
      duration_ms: retrievals[0].ms || 0,
      summary: `初排 ${retrievals[0].pre?.length || 0} 条，精排前 ${retrievals[0].top?.length || 0} 条（拆分子查询 ${retrievals[0].subqueries || 1} 个）`,
      detail: retrievals[0],
    });
  }
  if (turns[0]) {
    steps.push({
      stage: `2. 首轮模型决策（${turns[0].action}）`,
      kind: turns[0].action === "lookup" ? "tool" : "gate",
      duration_ms: turns[0].ms || 0,
      summary: turns[0].action === "lookup"
        ? `证据不足，决定调用工具 ${trace.tool || ""}`
        : `首轮直接给出结论（消耗 ${turns[0].tokens ?? "-"} tokens）`,
      detail: turns[0],
    });
  }
  if (trace.tool) {
    steps.push({
      stage: `3. 只读工具执行：${trace.tool}`,
      kind: "tool",
      duration_ms: trace.tool_ms || 0,
      summary: `新增可引用句柄：${(trace.added || []).join(", ") || "无新增"}`,
      detail: { tool: trace.tool, added: trace.added || [], retrieval: retrievals[1] || null, coverage: res.coverage || {} },
    });
  }
  if (turns[1]) {
    steps.push({
      stage: `4. 终轮带证输出（${turns[1].action}）`,
      kind: "gate",
      duration_ms: turns[1].ms || 0,
      summary: `完成快照核验并生成 ${res.citations?.length || 0} 条引用（消耗 ${turns[1].tokens ?? "-"} tokens）`,
      detail: turns[1],
    });
  }

  state.activeTrace = {
    trace_id: res.request_id || "agent",
    total_duration_ms: steps.reduce((acc, s) => acc + (s.duration_ms || 0), 0) || 1,
    stages: steps,
  };
  state.selectedSpanIdx = Math.min(steps.length - 1, 1);
  window.renderWaterfallStudio(state.activeTrace);
};

function renderSpanInspector(st) {
  if (!st) {
    return `<div class="empty-state" style="padding:20px">发起一次提问或操作后，点击上方任意阶段即可查看结构化细节。</div>`;
  }
  const det = st.detail || {};
  const scores = Array.isArray(det.scores) && det.scores.length
    ? `<div style="margin-bottom:10px">
        <div style="font-size:11.5px;font-weight:700;color:var(--ink-secondary);margin-bottom:5px">Top 精排相关度得分</div>
        <div class="row">${det.scores.slice(0, 6).map((sc, idx) =>
          `<span class="tag tag-mono">#${idx + 1}: ${sc == null ? "—" : Number(sc).toFixed(3)}</span>`
        ).join("")}</div>
      </div>`
    : "";

  return `
    <div class="row-between" style="margin-bottom:8px">
      <strong style="font-size:13.5px">${esc(st.stage)}</strong>
      <span class="tag tag-mono">${st.duration_ms} ms</span>
    </div>
    <div class="entry-card" style="margin-bottom:10px;font-size:12.5px;color:var(--ink-secondary)">
      ${esc(st.summary || "无摘要")}
    </div>
    ${scores}
    <details>
      <summary style="cursor:pointer;font-size:12px;color:var(--ink-muted);font-weight:600">展开阶段原始数据 JSON</summary>
      <pre style="font-size:11px;font-family:var(--font-mono);background:var(--ink);color:#f5f3ee;padding:10px;border-radius:8px;overflow:auto;max-height:200px;margin-top:8px">${esc(JSON.stringify(det, null, 2))}</pre>
    </details>
  `;
}

window.renderWaterfallStudio = function (tr) {
  const wfBox = $("waterfallList");
  const insBox = $("spanInspector");
  if (!wfBox || !insBox) return;
  if (!tr || !(tr.stages || []).length) {
    wfBox.innerHTML = "";
    insBox.innerHTML = renderSpanInspector(null);
    return;
  }
  const stages = tr.stages || [];
  const totalMs = Math.max(1, Number(tr.total_duration_ms || 1));
  let cursor = 0;
  wfBox.innerHTML = stages.map((st, idx) => {
    const start = st.start_ms != null ? Number(st.start_ms) : cursor;
    const dur = Number(st.duration_ms || 0);
    cursor = start + dur;
    const leftPct = Math.min(90, Math.max(0, (start / totalMs) * 100));
    const widthPct = Math.min(100 - leftPct, Math.max(8, (dur / totalMs) * 100));
    const sel = idx === state.selectedSpanIdx;
    return `
      <div class="wf-row ${sel ? "selected" : ""}" data-kind="${esc(st.kind || "recall")}" onclick="selectSpan(${idx})">
        <div class="row-between">
          <span style="font-size:12.5px;font-weight:700">${esc(st.stage)}</span>
          <span class="tag tag-mono">${dur} ms</span>
        </div>
        <div class="gantt-track"><div class="gantt-bar" style="left:${leftPct.toFixed(1)}%;width:${widthPct.toFixed(1)}%"></div></div>
      </div>
    `;
  }).join("");
  insBox.innerHTML = renderSpanInspector(stages[state.selectedSpanIdx] || stages[0]);
};
