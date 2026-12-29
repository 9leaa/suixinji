// Langfuse + Arize Phoenix 风格双栏 Trace 瀑布流 + 召回/精排斜率流向图 (Rank-Shift Slope Chart)
window.renderTraceHistory = function (traces) {
  const box = $("traceHistoryList");
  if (!traces.length) {
    box.innerHTML = `<div style="font-size:12px;color:var(--muted)">暂无轨迹，点击左侧任意快捷问题立即体验全链路埋点。</div>`;
    return;
  }
  const opMap = {
    ask: ["提问检索", "pill-blue"],
    record_note: ["写入演化", "pill-green"],
    edit_note: ["修订重抽", "pill-amber"],
    forget_note: ["遗忘脱敏", "pill-rose"],
    manual_update_conflict: ["CAS 拦截", "pill-rose"],
  };
  box.innerHTML = traces.slice(0, 10).map((tr, i) => {
    const [lbl, cls] = opMap[tr.operation] || [tr.operation, "pill"];
    const active = state.activeTrace && state.activeTrace.trace_id === tr.trace_id;
    return `
      <div class="item-box" style="cursor:pointer;padding:8px 10px;border-color:${active ? "var(--primary)" : "var(--border)"};background:${active ? "#eff6ff" : "#fff"}" onclick="selectTrace(${i})">
        <div class="row" style="justify-content:space-between">
          <div class="row"><span class="pill ${cls}">${lbl}</span><strong style="font-size:12px">${esc((tr.input || "").slice(0, 26))}</strong></div>
          <span style="font-size:11px;color:var(--muted)">${tr.total_duration_ms} ms</span>
        </div>
        <div style="font-size:11px;color:var(--muted);margin-top:2px">${esc(tr.result_summary || "")}</div>
      </div>
    `;
  }).join("");
};

function selectTrace(idx) {
  const tr = (state.overview?.traces || [])[idx];
  if (!tr) return;
  state.activeTrace = tr;
  state.selectedSpanIdx = Math.min(1, (tr.stages || []).length - 1);
  window.renderWaterfallStudio(tr);
  window.renderTraceHistory(state.overview.traces || []);
}

function selectSpan(idx) {
  state.selectedSpanIdx = idx;
  if (state.activeTrace) window.renderWaterfallStudio(state.activeTrace);
}

function renderSlopeChart(rows) {
  if (!rows || rows.length < 2 || rows.every((r) => r.rerank_score == null)) return "";
  const top = rows.slice(0, 6);
  const W = 440, H = 30 + top.length * 26;
  const preOrder = [...top].sort((a, b) => (a.pre_rank || 99) - (b.pre_rank || 99));
  const preY = {};
  preOrder.forEach((r, i) => { preY[r.id] = 28 + i * 24; });

  const lines = top.map((r, postIdx) => {
    const y2 = 28 + postIdx * 24;
    const y1 = preY[r.id] ?? y2;
    const d = (r.pre_rank || postIdx + 1) - (r.post_rank || postIdx + 1);
    const col = d > 0 ? "#059669" : (d < 0 ? "#e11d48" : "#94a3b8");
    const lbl = esc(String(r.title || r.preview || r.id).slice(0, 14));
    return `
      <text x="128" y="${y1 + 4}" text-anchor="end" font-size="10.5" fill="#475569">#${r.pre_rank || postIdx + 1} ${lbl}</text>
      <circle cx="136" cy="${y1}" r="3.5" fill="${col}"/>
      <path d="M136,${y1} C190,${y1} 230,${y2} 284,${y2}" fill="none" stroke="${col}" stroke-width="${d !== 0 ? 2.2 : 1.3}" opacity="0.85"/>
      <circle cx="284" cy="${y2}" r="4" fill="${col}"/>
      <text x="292" y="${y2 + 4}" font-size="10.5" fill="#0f172a" font-weight="600">#${r.post_rank || postIdx + 1} (${(r.rerank_score || 0).toFixed(2)}) ${d > 0 ? "↑" + d : (d < 0 ? "↓" + (-d) : "")}</text>
    `;
  }).join("");

  return `
    <div style="margin:10px 0 8px;padding:8px 10px;background:#fff;border:1px solid var(--border);border-radius:9px">
      <div style="font-size:11.5px;font-weight:700;color:var(--violet);margin-bottom:4px">Cross-Encoder 精排升降位斜率图（左：RRF 初排 → 右：神经精排终排）</div>
      <svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:${W}px;height:auto">
        <text x="128" y="13" text-anchor="end" font-size="10" fill="#64748b">初排位 (BM25+向量)</text>
        <text x="292" y="13" font-size="10" fill="#64748b">精排终位 (置信度)</text>
        ${lines}
      </svg>
    </div>
  `;
}

function scoreBarHtml(val, maxVal = 1.0) {
  if (val == null) return `<span style="color:var(--muted)">—</span>`;
  const pct = Math.min(100, Math.max(3, Math.round((Number(val) / maxVal) * 100)));
  const col = pct >= 65 ? "#059669" : (pct >= 30 ? "#d97706" : "#e11d48");
  return `<span class="score-bar-wrap"><span class="score-bar" style="width:${pct}%;background:${col}"></span></span>${Number(val).toFixed(3)}`;
}

function renderSpanInspector(st) {
  if (!st) return `<div style="color:var(--muted)">点击左侧瀑布图中的任意阶段 Span 查看详尽输入/输出与相关性打分。</div>`;
  const det = st.detail || {};
  const rows = det.ranked_top || [];
  const slopeSvg = renderSlopeChart(rows);
  const tbl = rows.length ? `
    <table class="rank-tbl">
      <thead><tr><th>终位</th><th>升降</th><th>候选对象</th><th>词法</th><th>向量余弦</th><th>精排置信度</th><th>终分</th></tr></thead>
      <tbody>
        ${rows.slice(0, 8).map((r, i) => {
          const d = r.rank_delta || 0;
          const dHtml = d > 0 ? `<span class="delta-up">↑${d}</span>` : (d < 0 ? `<span class="delta-down">↓${-d}</span>` : `<span class="delta-flat">—</span>`);
          const label = r.title || r.preview || r.id;
          return `<tr>
            <td><strong>#${r.post_rank || i + 1}</strong></td>
            <td>${dHtml}</td>
            <td title="${esc(label)}">${esc(String(label).slice(0, 22))}</td>
            <td>${r.bm25_rank ? `#${r.bm25_rank}` : "—"}</td>
            <td>${scoreBarHtml(r.vector_score, 1.0)}</td>
            <td>${r.rerank_score != null ? scoreBarHtml(r.rerank_score, 1.0) : `<span class="pill">未开</span>`}</td>
            <td><strong>${(r.final_score ?? r.rrf_score ?? 0).toFixed(3)}</strong></td>
          </tr>`;
        }).join("")}
      </tbody>
    </table>
  ` : "";

  return `
    <div class="row" style="justify-content:space-between;margin-bottom:8px">
      <strong style="font-size:14px">${esc(st.stage)}</strong>
      <div class="row">
        <span class="pill pill-blue">${esc(st.kind || "span")}</span>
        <span class="pill">${st.duration_ms} ms</span>
      </div>
    </div>
    <div style="font-size:12.5px;color:#334155;margin-bottom:8px;padding:8px 10px;background:#fff;border-radius:8px;border:1px solid var(--border)">
      ${esc(st.summary || "")}
    </div>
    ${slopeSvg}
    ${tbl}
    <details style="margin-top:10px">
      <summary style="cursor:pointer;font-size:12px;color:var(--muted);font-weight:600">查看该阶段原始结构化埋点 JSON</summary>
      <pre style="font-size:11px;background:#0f172a;color:#e2e8f0;padding:10px;border-radius:8px;overflow:auto;max-height:190px">${esc(JSON.stringify(det, null, 2))}</pre>
    </details>
  `;
}

window.renderWaterfallStudio = function (tr) {
  const wfBox = $("waterfallList");
  const insBox = $("spanInspector");
  if (!tr || !(tr.stages || []).length) {
    wfBox.innerHTML = `<div style="color:var(--muted);font-size:12.5px">发起一次提问或写入，这里将呈现 Langfuse 风格时间轴瀑布图。</div>`;
    insBox.innerHTML = renderSpanInspector(null);
    return;
  }
  const stages = tr.stages || [];
  const totalMs = Math.max(0.2, Number(tr.total_duration_ms || 0.2));
  const kindBadge = { route: "意图", recall: "双路召回", rerank: "精排过滤", tool: "工具调用", gate: "防幻觉门控", write: "落库", mutate: "演化" };
  let cursor = 0;
  wfBox.innerHTML = stages.map((st, idx) => {
    const start = st.start_ms != null ? Number(st.start_ms) : cursor;
    const dur = Number(st.duration_ms || 0);
    cursor = start + dur;
    const leftPct = Math.min(92, Math.max(0, (start / totalMs) * 100));
    const widthPct = Math.min(100 - leftPct, Math.max(5, (dur / totalMs) * 100));
    const sel = idx === state.selectedSpanIdx;
    return `
      <div class="wf-row ${sel ? "selected" : ""}" data-kind="${esc(st.kind || "route")}" onclick="selectSpan(${idx})">
        <div class="row" style="justify-content:space-between">
          <span style="font-size:12px;font-weight:700">${esc(st.stage)}</span>
          <span class="pill">${dur} ms</span>
        </div>
        <div class="row" style="justify-content:space-between;margin-top:3px">
          <span class="pill pill-blue">${kindBadge[st.kind] || st.kind}</span>
          <span style="font-size:11px;color:var(--muted)">+${start.toFixed(1)} ms</span>
        </div>
        <div class="gantt-track"><div class="gantt-bar" style="left:${leftPct.toFixed(1)}%;width:${widthPct.toFixed(1)}%"></div></div>
      </div>
    `;
  }).join("");
  insBox.innerHTML = renderSpanInspector(stages[state.selectedSpanIdx] || stages[0]);
};
