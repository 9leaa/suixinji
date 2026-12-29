// 全链路阶段观测 + 召回/精排排名对照表 + 多轮数据飞轮趋势图与难例库
function renderTraceHistory(traces) {
  const box = $("traceHistoryList");
  if (!traces.length) {
    box.innerHTML = `<div style="font-size:12.5px;color:var(--muted)">暂无埋点轨迹，先试着记一笔或提个问题。</div>`;
    return;
  }
  const opMap = {
    ask: ["提问检索", "pill-blue"],
    record_note: ["记一笔写入", "pill-green"],
    edit_note: ["修订重抽", "pill-amber"],
    forget_note: ["遗忘脱敏", "pill-rose"],
    manual_update_conflict: ["CAS 冲突拦截", "pill-rose"],
    manual_update: ["手工锁定", "pill-violet"],
    demo_seed: ["演示数据", "pill"],
  };
  box.innerHTML = traces.slice(0, 12).map((tr, i) => {
    const [lbl, cls] = opMap[tr.operation] || [tr.operation, "pill"];
    const active = state.activeTrace && state.activeTrace.trace_id === tr.trace_id;
    return `
      <div class="item-box" style="cursor:pointer;padding:9px 11px;border-color:${active ? "var(--primary)" : "var(--border)"};background:${active ? "#f8fbff" : "#fff"}" onclick="selectTrace(${i})">
        <div class="row" style="justify-content:space-between">
          <div class="row"><span class="pill ${cls}">${lbl}</span><strong style="font-size:12.5px">${esc((tr.input || "").slice(0, 28))}</strong></div>
          <span style="font-size:11.5px;color:var(--muted)">${tr.total_duration_ms} ms</span>
        </div>
        <div style="font-size:11.5px;color:var(--muted);margin-top:3px">${esc(tr.result_summary || "")}</div>
      </div>
    `;
  }).join("");
}

function selectTrace(idx) {
  const tr = (state.overview && state.overview.traces || [])[idx];
  if (!tr) return;
  state.activeTrace = tr;
  renderActiveTrace(tr);
  renderTraceHistory(state.overview.traces || []);
}

function renderRankTable(rows) {
  if (!rows || !rows.length) return "";
  return `
    <table class="rank-tbl">
      <thead><tr><th>排位</th><th>变化</th><th>对象</th><th>词法</th><th>向量</th><th>精排</th><th>终分</th></tr></thead>
      <tbody>
        ${rows.slice(0, 6).map((r, i) => {
          const d = r.rank_delta || 0;
          const dHtml = d > 0 ? `<span class="delta-up">↑${d}</span>` : (d < 0 ? `<span class="delta-down">↓${-d}</span>` : `<span class="delta-flat">—</span>`);
          const label = r.title || r.preview || r.id;
          return `<tr>
            <td>#${r.post_rank || i + 1}</td>
            <td>${dHtml}</td>
            <td title="${esc(label)}">${esc(String(label).slice(0, 24))}</td>
            <td>${r.bm25_rank ? `#${r.bm25_rank}` : "—"}</td>
            <td>${r.vector_score ? r.vector_score.toFixed(3) : "—"}</td>
            <td>${r.rerank_score != null ? r.rerank_score.toFixed(3) : "未开"}</td>
            <td><strong>${(r.final_score ?? r.rrf_score ?? 0).toFixed(3)}</strong></td>
          </tr>`;
        }).join("")}
      </tbody>
    </table>
  `;
}

function renderActiveTrace(tr) {
  const box = $("traceDetailBox");
  if (!tr) {
    box.innerHTML = `<div style="color:var(--muted);font-size:13px">执行任意写入或提问后，这里会实时展示每个阶段的耗时占比、词法/向量/精排对比、工具调用与门控判定。</div>`;
    return;
  }
  const totalMs = Math.max(0.1, Number(tr.total_duration_ms || 0.1));
  const stages = tr.stages || [];
  box.innerHTML = `
    <div class="row" style="justify-content:space-between;margin-bottom:10px">
      <div><strong style="font-size:14px">${esc(tr.input || tr.operation)}</strong>
      <div style="font-size:12px;color:var(--muted)">轨迹 ID: ${esc(tr.trace_id || "live")} · ${esc(tr.result_summary || "")}</div></div>
      <span class="pill pill-blue">总耗时 ${tr.total_duration_ms} ms</span>
    </div>
    <div class="list">
      ${stages.map((st) => {
        const pct = Math.min(100, Math.max(4, Math.round((Number(st.duration_ms || 0) / totalMs) * 100)));
        const tbl = st.detail && st.detail.ranked_top ? renderRankTable(st.detail.ranked_top) : "";
        return `
          <div class="stage-card" data-kind="${esc(st.kind || "route")}">
            <div class="row" style="justify-content:space-between">
              <strong style="font-size:13px">${esc(st.stage)}</strong>
              <span class="pill">${st.duration_ms} ms（${pct}%）</span>
            </div>
            <div style="font-size:12.5px;color:#334155;margin-top:4px">${esc(st.summary || "")}</div>
            <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
            ${tbl}
          </div>
        `;
      }).join("")}
    </div>
  `;
}

async function loadFlywheel() {
  const data = await api("/api/flywheel");
  state.flywheel = data;
  if (!data.available) {
    $("flywheelSummary").innerHTML = `<div class="item-box">尚未发现飞轮测评结果，请运行 <code>eval/flywheel_runner.py</code>。</div>`;
    return;
  }
  const iters = data.iterations || [];
  const last = iters[iters.length - 1] || {};
  const hc = data.hard_cases_summary || {};
  const gateOk = data.gate_passed;
  $("flywheelSummary").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">自动化回归门禁</div>
      <div class="kpi-value" style="color:${gateOk ? "var(--emerald)" : "var(--rose)"}">${gateOk ? "全部通过" : "拦截阻断"}</div>
      <div class="kpi-sub">PG 01-07 不变量 + 日期/任务 100%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">飞轮自动攻克难例</div>
      <div class="kpi-value">${hc.resolved || 0} / ${hc.total_mined || 0}</div>
      <div class="kpi-sub">闭环解决率 ${Math.round(((hc.resolved || 0) / Math.max(1, hc.total_mined || 1)) * 100)}%，剩余 ${hc.still_open || 0} 条</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">TraceTodo 中文测集召回 / 拒答</div>
      <div class="kpi-value">${Math.round((last.tracetodo_zh100?.test?.search?.context_group_recall || 0) * 100)}% / ${Math.round((last.tracetodo_zh100?.test?.unanswerable?.abstain_rate || 0) * 100)}%</div>
      <div class="kpi-sub">Hard 测集召回 ${Math.round((last.tracetodo_zh100_hard?.test?.search?.context_group_recall || 0) * 100)}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">LoCoMo-10 国际榜单</div>
      <div class="kpi-value">${Math.round((last.locomo10?.qa?.overall_judge_acc || 0) * 100)}% QA</div>
      <div class="kpi-sub">全量检索 R@10 = ${(last.locomo10?.retrieval?.["recall@10"] * 100 || 0).toFixed(1)}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">LongMemEval-S 国际榜单</div>
      <div class="kpi-value">${(last.longmemeval_s?.retrieval?.["recall@5"] * 100 || 0).toFixed(1)}% R@5</div>
      <div class="kpi-sub">NDCG@5 = ${(last.longmemeval_s?.retrieval?.["ndcg@5"] * 100 || 0).toFixed(1)}% · QA = ${((last.longmemeval_s?.qa?.overall_judge_acc || 0) * 100).toFixed(1)}%</div>
    </div>
  `;
  renderFlywheelChart(iters);
  renderIterationCards(iters);
  renderHardCases();
}

function renderFlywheelChart(iters) {
  const W = 760, H = 240, pad = { l: 46, r: 20, t: 18, b: 36 };
  const series = [
    { name: "TraceTodo-100 测集召回", color: "#2563eb", fn: (it) => (it.tracetodo_zh100?.test?.search?.context_group_recall || 0) * 100 },
    { name: "TraceTodo-Hard 测集召回", color: "#7c3aed", fn: (it) => (it.tracetodo_zh100_hard?.test?.search?.context_group_recall || 0) * 100 },
    { name: "LongMemEval-S R@5", color: "#059669", fn: (it) => (it.longmemeval_s?.retrieval?.["recall@5"] || 0) * 100 },
    { name: "LoCoMo-10 R@10", color: "#d97706", fn: (it) => (it.locomo10?.retrieval?.["recall@10"] || 0) * 100 },
  ];
  const n = Math.max(2, iters.length);
  const xPos = (i) => pad.l + (i * (W - pad.l - pad.r)) / (n - 1);
  const yPos = (v) => H - pad.b - (v * (H - pad.t - pad.b)) / 100;
  const grid = [0, 25, 50, 75, 100].map((v) =>
    `<line x1="${pad.l}" y1="${yPos(v)}" x2="${W - pad.r}" y2="${yPos(v)}" stroke="#e2e8f0" stroke-dasharray="3,3"/>`
    + `<text x="${pad.l - 8}" y="${yPos(v) + 4}" text-anchor="end" font-size="11" fill="#64748b">${v}%</text>`
  ).join("");
  const xLabels = iters.map((it, i) =>
    `<text x="${xPos(i)}" y="${H - 12}" text-anchor="middle" font-size="11.5" fill="#334155" font-weight="600">${esc(it.iteration_id.toUpperCase())}</text>`
  ).join("");
  const paths = series.map((s) => {
    const pts = iters.map((it, i) => [xPos(i), yPos(s.fn(it)), s.fn(it)]);
    const d = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
    const dots = pts.map((p) => `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="4" fill="${s.color}" stroke="#fff" stroke-width="1.5"><title>${s.name}: ${p[2].toFixed(1)}%</title></circle>`).join("");
    return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2.5" stroke-linecap="round"/>${dots}`;
  }).join("");
  const legend = series.map((s) => `<span class="pill" style="color:${s.color};background:#f8fafc;border:1px solid var(--border)">● ${s.name}</span>`).join(" ");
  $("flywheelChart").innerHTML = `<div class="row" style="margin-bottom:8px">${legend}</div><svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:${W}px;height:auto">${grid}${xLabels}${paths}</svg>`;
}

function renderIterationCards(iters) {
  $("iterationList").innerHTML = iters.map((it) => `
    <div class="item-box">
      <div class="row" style="justify-content:space-between;margin-bottom:4px">
        <strong>${esc(it.name)}</strong>
        <span class="pill pill-blue">${esc(it.iteration_id)}</span>
      </div>
      <ul style="margin:6px 0 0;padding-left:18px;font-size:12.5px;color:#334155">
        ${(it.mechanism_changes || []).map((c) => `<li>${esc(c)}</li>`).join("")}
      </ul>
    </div>
  `).join("");
}

function setHardFilter(f) {
  state.hardFilter = f;
  renderHardCases();
}

function renderHardCases() {
  const all = (state.flywheel && state.flywheel.hard_cases) || [];
  const filtered = all.filter((c) => state.hardFilter === "all" || c.status === state.hardFilter);
  $("hardCasesBox").innerHTML = filtered.slice(0, 24).map((c) => `
    <div class="item-box" style="padding:10px 12px">
      <div class="row" style="justify-content:space-between">
        <div class="row">
          <span class="pill ${c.status === "resolved" ? "pill-green" : "pill-rose"}">${c.status === "resolved" ? `已攻克 (${c.resolved_in})` : "待攻克"}</span>
          <span class="pill">${esc(c.dataset)} · ${esc(c.split)}</span>
          <span class="pill pill-amber">${esc(c.failure_type)}</span>
        </div>
        <span style="font-size:11.5px;color:var(--muted)">发现于 ${esc(c.discovered_in)}</span>
      </div>
      <div style="font-size:13px;margin-top:5px">${esc(c.question)}</div>
    </div>
  `).join("") || `<div style="color:var(--muted);font-size:13px">当前筛选下无难例</div>`;
}
