// 评测趋势与 A/B 实验对比视图
window.loadFlywheelStudio = async function () {
  const [fw, exps, fb] = await Promise.all([api("/api/flywheel"), api("/api/flywheel/experiments"), api("/api/feedback")]);
  state.flywheel = fw;
  state.experiments = exps;
  renderFlywheelKPIs(fw, fb);
  renderFlywheelTrendSvg(fw.iterations || []);
  populateExperimentSelectors(exps);
  renderHumanFeedbackList(fb);
  await loadExperimentDiff();
};

function renderFlywheelKPIs(fw, fb) {
  const iters = fw.iterations || [];
  const last = iters[iters.length - 1] || {};
  const hc = fw.hard_cases_summary || {};
  $("flywheelSummary").innerHTML = `
    <div class="diff-box">
      <div class="kpi-label">回归门禁</div>
      <div class="kpi-value" style="color:${fw.gate_passed ? "var(--teal)" : "var(--brick)"}">${fw.gate_passed ? "PASS" : "待查"}</div>
      <div class="kpi-sub">核心并发与工具契约</div>
    </div>
    <div class="diff-box">
      <div class="kpi-label">难例解决率</div>
      <div class="kpi-value">${hc.resolved || 0} / ${hc.total_mined || 0}</div>
      <div class="kpi-sub">${Math.round(((hc.resolved || 0) / Math.max(1, hc.total_mined || 1)) * 100)}% 已攻克</div>
    </div>
    <div class="diff-box">
      <div class="kpi-label">盲测召回 / 拒答</div>
      <div class="kpi-value">${Math.round((last.tracetodo_zh100?.test?.search?.context_group_recall || 0) * 100)}% / ${Math.round((last.tracetodo_zh100?.test?.unanswerable?.abstain_rate || 0) * 100)}%</div>
      <div class="kpi-sub">强干扰 Hard ${Math.round((last.tracetodo_zh100_hard?.test?.search?.context_group_recall || 0) * 100)}%</div>
    </div>
    <div class="diff-box">
      <div class="kpi-label">人工反馈黄金集</div>
      <div class="kpi-value">${fb.total || 0} 条</div>
      <div class="kpi-sub">👍 ${fb.positive || 0} · 👎 ${fb.negative || 0}</div>
    </div>
  `;
}

function renderFlywheelTrendSvg(iters) {
  if (!iters.length) {
    $("flywheelChart").innerHTML = `<div class="empty-state">暂无多轮评测报告数据</div>`;
    return;
  }
  const W = 920, H = 220, pad = { l: 46, r: 22, t: 18, b: 34 };
  const series = [
    { name: "盲测召回", color: "#1d4ed8", fn: (it) => (it.tracetodo_zh100?.test?.search?.context_group_recall || 0) * 100 },
    { name: "Hard 盲测召回", color: "#6d28d9", fn: (it) => (it.tracetodo_zh100_hard?.test?.search?.context_group_recall || 0) * 100 },
    { name: "LongMemEval R@5", color: "#0f766e", fn: (it) => (it.longmemeval_s?.retrieval?.["recall@5"] || 0) * 100 },
    { name: "LoCoMo R@10", color: "#b45309", fn: (it) => (it.locomo10?.retrieval?.["recall@10"] || 0) * 100 },
    { name: "LoCoMo QA", color: "#be123c", fn: (it) => it.locomo10?.qa?.overall_judge_acc != null ? it.locomo10.qa.overall_judge_acc * 100 : null },
  ];
  const n = Math.max(2, iters.length);
  const xPos = (i) => pad.l + (i * (W - pad.l - pad.r)) / (n - 1);
  const yPos = (v) => H - pad.b - (v * (H - pad.t - pad.b)) / 100;
  const grid = [0, 25, 50, 75, 100].map((v) =>
    `<line x1="${pad.l}" y1="${yPos(v)}" x2="${W - pad.r}" y2="${yPos(v)}" stroke="#e5e2d9" stroke-dasharray="3,3"/>`
    + `<text x="${pad.l - 8}" y="${yPos(v) + 4}" text-anchor="end" font-size="11" fill="#8c857b">${v}%</text>`
  ).join("");
  const xLbl = iters.map((it, i) => `<text x="${xPos(i)}" y="${H - 10}" text-anchor="middle" font-size="11" fill="#1c1917" font-weight="700">${esc(it.iteration_id.toUpperCase())}</text>`).join("");
  const paths = series.map((s) => {
    const pts = iters.map((it, i) => ({ x: xPos(i), y: s.fn(it) != null ? yPos(s.fn(it)) : null, v: s.fn(it) })).filter((p) => p.y != null);
    const d = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
    const dots = pts.map((p) => `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4" fill="${s.color}" stroke="#fff" stroke-width="1.5"><title>${s.name}: ${p.v.toFixed(1)}%</title></circle>`).join("");
    return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2.2" stroke-linecap="round"/>${dots}`;
  }).join("");
  const legend = series.map((s) => `<span class="tag" style="color:${s.color};background:var(--surface);border:1px solid var(--border)">● ${s.name}</span>`).join(" ");
  $("flywheelChart").innerHTML = `<div class="row" style="margin-bottom:8px">${legend}</div><svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto">${grid}${xLbl}${paths}</svg>`;
}

function populateExperimentSelectors(exps) {
  const all = [...(exps.custom || []), ...(exps.built_in || [])];
  const opts = all.map((e) => `<option value="${esc(e.exp_id)}">[${esc(e.exp_id)}] ${esc(e.name.slice(0, 28))}</option>`).join("");
  const selA = $("diffExpA"), selB = $("diffExpB");
  const prevA = selA.value, prevB = selB.value;
  selA.innerHTML = opts;
  selB.innerHTML = opts;
  selA.value = all.some((e) => e.exp_id === prevA) ? prevA : (all.some((e) => e.exp_id === "iter1") ? "iter1" : all[0]?.exp_id || "");
  selB.value = all.some((e) => e.exp_id === prevB) ? prevB : (all.some((e) => e.exp_id === "iter4") ? "iter4" : all[0]?.exp_id || "");
}

async function loadExperimentDiff() {
  const a = $("diffExpA").value, b = $("diffExpB").value;
  if (!a || !b) return;
  const d = await api(`/api/flywheel/diff?exp_a=${encodeURIComponent(a)}&exp_b=${encodeURIComponent(b)}`);
  const fmtD = (v, invert = false) => {
    const good = invert ? v < 0 : v > 0;
    const cls = v === 0 ? "delta-flat" : (good ? "delta-up" : "delta-down");
    return `<span class="${cls}">${v > 0 ? "+" : ""}${v}${invert ? " 题" : "%"}</span>`;
  };
  $("diffScorecards").innerHTML = `
    <div class="diff-box"><div class="kpi-label">强干扰召回</div><div class="kpi-value">${(d.exp_b.metrics.hard100_recall * 100).toFixed(1)}%</div><div class="kpi-sub">较基线：${fmtD(d.deltas.recall_delta)}</div></div>
    <div class="diff-box"><div class="kpi-label">无答案拒答率</div><div class="kpi-value">${(d.exp_b.metrics.hard100_unans * 100).toFixed(1)}%</div><div class="kpi-sub">较基线：${fmtD(d.deltas.unans_delta)}</div></div>
    <div class="diff-box"><div class="kpi-label">净修复 (Wins)</div><div class="kpi-value" style="color:var(--teal)">+${d.counts.wins} 题</div><div class="kpi-sub">从错变对</div></div>
    <div class="diff-box"><div class="kpi-label">退化 / 顽固错题</div><div class="kpi-value" style="color:${d.counts.regressions ? "var(--brick)" : "var(--ink)"}">${d.counts.regressions} / ${d.counts.still_failing}</div><div class="kpi-sub">错题净变：${fmtD(d.deltas.failures_delta, true)}</div></div>
  `;
  renderErrorHeatmap(d.heatmap || {});
  renderDiffCases(d);
}

function renderErrorHeatmap(hm) {
  const cats = Object.keys(hm);
  const ftypes = ["recall_miss", "rerank_drop", "gate_over_abstain", "unanswerable_false_positive"];
  const flbl = { recall_miss: "召回漏检", rerank_drop: "精排跌落", gate_over_abstain: "门控误拒", unanswerable_false_positive: "无答案幻觉" };
  if (!cats.length) {
    $("errorHeatmapBox").innerHTML = `<div class="entry-card" style="color:var(--teal);background:var(--teal-soft);border-color:var(--teal-border)">实验 B 在当前错误分类矩阵中 0 失误。</div>`;
    return;
  }
  $("errorHeatmapBox").innerHTML = `
    <table class="heatmap-tbl">
      <thead><tr><th>类别 \\ 阶段</th>${ftypes.map((t) => `<th>${flbl[t]}</th>`).join("")}</tr></thead>
      <tbody>
        ${cats.map((c) => `<tr><th style="text-align:left">${esc(c)}</th>${ftypes.map((t) => {
          const n = (hm[c] && hm[c][t]) || 0;
          const bg = n === 0 ? "var(--surface-subtle)" : (n >= 3 ? "var(--brick-soft)" : "var(--ochre-soft)");
          const col = n === 0 ? "var(--ink-muted)" : (n >= 3 ? "var(--brick)" : "var(--ochre)");
          return `<td style="background:${bg};color:${col};font-weight:${n ? 700 : 400}">${n}</td>`;
        }).join("")}</tr>`).join("")}
      </tbody>
    </table>
  `;
}

function jumpTestQuestion(question) {
  switchTab("workbench");
  $("askInput").value = question;
  submitAsk(question);
}

function renderDiffCases(d) {
  const mkList = (arr, badge, cls) => arr.slice(0, 12).map((c) => `
    <div class="entry-card">
      <div class="row-between">
        <div class="row"><span class="tag ${cls}">${badge}</span><span class="tag">${esc(c.category)}</span><span class="tag tag-ochre">${esc(c.failure_type)}</span></div>
        <button class="btn btn-sm btn-ghost" onclick="jumpTestQuestion(${JSON.stringify(c.question).replace(/"/g, "&quot;")})">去复现 →</button>
      </div>
      <div style="font-size:12.5px;margin-top:5px">${esc(c.question)}</div>
    </div>
  `).join("");
  $("diffCasesBox").innerHTML =
    (d.regressions.length ? mkList(d.regressions, "退化", "tag-brick") : "") +
    (d.still_failing.length ? mkList(d.still_failing, "顽固", "tag-ochre") : "") +
    (d.wins.length ? mkList(d.wins, "修复", "tag-teal") : "") ||
    `<div class="empty-state">两个实验逐题表现一致</div>`;
}

function renderHumanFeedbackList(fb) {
  const items = fb.items || [];
  $("humanFeedbackBox").innerHTML = items.slice(0, 15).map((it) => `
    <div class="entry-card">
      <div class="row-between">
        <div class="row">
          <span class="tag ${it.rating === "up" ? "tag-teal" : "tag-brick"}">${it.rating === "up" ? "👍 准确" : "👎 难例"}</span>
          <span class="tag">${esc(it.space_id)}</span>
          ${it.failure_type && it.failure_type !== "pass" ? `<span class="tag tag-ochre">${esc(it.failure_type)}</span>` : ""}
        </div>
        <button class="btn btn-sm btn-ghost" onclick="jumpTestQuestion(${JSON.stringify(it.question).replace(/"/g, "&quot;")})">重跑</button>
      </div>
      <div style="font-size:12.5px;margin-top:5px">${esc(it.question)}</div>
      ${it.expected_answer ? `<div style="font-size:11.5px;color:var(--teal);margin-top:3px">期望：${esc(it.expected_answer)}</div>` : ""}
    </div>
  `).join("") || `<div class="empty-state">在「问答与记录」页给回答点 👍 或 👎 后会沉淀到这里</div>`;
}
