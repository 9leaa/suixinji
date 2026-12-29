// Braintrust + NVIDIA NeMo 风格数据飞轮工作台：在线参数实验、A/B 逐题 Diff 矩阵、错误根因热力图、人类黄金反馈集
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
    <div class="kpi-card">
      <div class="kpi-label">自动化回归门禁</div>
      <div class="kpi-value" style="color:${fw.gate_passed ? "var(--emerald)" : "var(--rose)"}">${fw.gate_passed ? "PASS 全通过" : "拦截"}</div>
      <div class="kpi-sub">PG 01-07 并发 + 工具 100%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">飞轮闭环攻克难例</div>
      <div class="kpi-value">${hc.resolved || 0} / ${hc.total_mined || 0}</div>
      <div class="kpi-sub">解决率 ${Math.round(((hc.resolved || 0) / Math.max(1, hc.total_mined || 1)) * 100)}% · 余 ${hc.still_open || 0} 条</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">TraceTodo 盲测召回 / 拒答</div>
      <div class="kpi-value">${Math.round((last.tracetodo_zh100?.test?.search?.context_group_recall || 0) * 100)}% / ${Math.round((last.tracetodo_zh100?.test?.unanswerable?.abstain_rate || 0) * 100)}%</div>
      <div class="kpi-sub">强干扰 Hard 盲测 ${Math.round((last.tracetodo_zh100_hard?.test?.search?.context_group_recall || 0) * 100)}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">国际榜单 LoCoMo / LongMemEval</div>
      <div class="kpi-value">${((last.locomo10?.qa?.overall_judge_acc || 0) * 100).toFixed(1)}% / ${((last.longmemeval_s?.qa?.overall_judge_acc || 0) * 100).toFixed(1)}%</div>
      <div class="kpi-sub">LongMemEval R@5 = ${((last.longmemeval_s?.retrieval?.["recall@5"] || 0) * 100).toFixed(1)}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">人工在线反馈黄金集</div>
      <div class="kpi-value">${fb.total || 0} 条</div>
      <div class="kpi-sub">👍 ${fb.positive || 0} 准确 · 👎 ${fb.negative || 0} 待修难例</div>
    </div>
  `;
}

function renderFlywheelTrendSvg(iters) {
  if (!iters.length) return;
  const W = 920, H = 235, pad = { l: 46, r: 22, t: 18, b: 34 };
  const series = [
    { name: "TraceTodo-100 盲测召回", color: "#2563eb", fn: (it) => (it.tracetodo_zh100?.test?.search?.context_group_recall || 0) * 100 },
    { name: "TraceTodo-Hard 盲测召回", color: "#7c3aed", fn: (it) => (it.tracetodo_zh100_hard?.test?.search?.context_group_recall || 0) * 100 },
    { name: "LongMemEval-S R@5", color: "#059669", fn: (it) => (it.longmemeval_s?.retrieval?.["recall@5"] || 0) * 100 },
    { name: "LoCoMo-10 R@10", color: "#d97706", fn: (it) => (it.locomo10?.retrieval?.["recall@10"] || 0) * 100 },
    { name: "LoCoMo-10 端到端 QA", color: "#e11d48", fn: (it) => it.locomo10?.qa?.overall_judge_acc != null ? it.locomo10.qa.overall_judge_acc * 100 : null },
  ];
  const n = Math.max(2, iters.length);
  const xPos = (i) => pad.l + (i * (W - pad.l - pad.r)) / (n - 1);
  const yPos = (v) => H - pad.b - (v * (H - pad.t - pad.b)) / 100;
  const grid = [0, 25, 50, 75, 100].map((v) =>
    `<line x1="${pad.l}" y1="${yPos(v)}" x2="${W - pad.r}" y2="${yPos(v)}" stroke="#e2e8f0" stroke-dasharray="3,3"/>`
    + `<text x="${pad.l - 8}" y="${yPos(v) + 4}" text-anchor="end" font-size="11" fill="#64748b">${v}%</text>`
  ).join("");
  const xLbl = iters.map((it, i) => `<text x="${xPos(i)}" y="${H - 10}" text-anchor="middle" font-size="11.5" fill="#0f172a" font-weight="700">${esc(it.iteration_id.toUpperCase())}</text>`).join("");
  const paths = series.map((s) => {
    const pts = iters.map((it, i) => ({ x: xPos(i), y: s.fn(it) != null ? yPos(s.fn(it)) : null, v: s.fn(it) })).filter((p) => p.y != null);
    const d = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
    const dots = pts.map((p) => `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="4.2" fill="${s.color}" stroke="#fff" stroke-width="1.6"><title>${s.name}: ${p.v.toFixed(1)}%</title></circle>`).join("");
    return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2.5" stroke-linecap="round"/>${dots}`;
  }).join("");
  const legend = series.map((s) => `<span class="pill" style="color:${s.color};background:#fff;border:1px solid var(--border)">● ${s.name}</span>`).join(" ");
  $("flywheelChart").innerHTML = `<div class="row" style="margin-bottom:8px">${legend}</div><svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto">${grid}${xLbl}${paths}</svg>`;
}

function populateExperimentSelectors(exps) {
  const all = [...(exps.custom || []), ...(exps.built_in || [])];
  const opts = all.map((e) => `<option value="${esc(e.exp_id)}">[${esc(e.exp_id)}] ${esc(e.name.slice(0, 32))}</option>`).join("");
  const selA = $("diffExpA"), selB = $("diffExpB");
  const prevA = selA.value, prevB = selB.value;
  selA.innerHTML = opts;
  selB.innerHTML = opts;
  selA.value = all.some((e) => e.exp_id === prevA) ? prevA : (all.some((e) => e.exp_id === "iter1") ? "iter1" : all[0]?.exp_id || "");
  selB.value = all.some((e) => e.exp_id === prevB) ? prevB : (all.some((e) => e.exp_id === "iter4") ? "iter4" : all[0]?.exp_id || "");

  // Populate live experiment target space dropdown (preserving current selection)
  const spSel = $("liveExpSpace");
  if (spSel && state.spaces.length) {
    const prevSp = spSel.value;
    spSel.innerHTML = `<option value="all">全部 10 个测试空间（100 题全量回归）</option>` +
      state.spaces.filter((s) => s.space_id.startsWith("test_") && s.space_id !== "test_mega_all_domains")
        .map((s) => `<option value="${esc(s.space_id)}">${esc(s.label)}（10 题快测）</option>`).join("");
    if (prevSp && Array.from(spSel.options).some((o) => o.value === prevSp)) spSel.value = prevSp;
  }
}

async function runLiveExperimentNow() {
  const btn = $("btnRunLiveExp");
  btn.disabled = true;
  btn.textContent = "⏳ 正在 PostgreSQL + RTX 4090 上实测…";
  try {
    const exp = await api("/api/flywheel/run-live-experiment", {
      method: "POST",
      body: JSON.stringify({
        name: $("liveExpName").value.trim() || "在线调参实验",
        space_id: $("liveExpSpace").value,
        enable_rerank: $("liveExpRerank").checked,
        rerank_min_prob: parseFloat($("liveExpMinProb").value),
        abstain_threshold: parseFloat($("liveExpAbstain").value),
        top_k: parseInt($("liveExpTopK").value, 10),
      }),
    });
    toast(`实验完成！召回 ${(exp.metrics.hard100_recall * 100).toFixed(1)}% · 拒答 ${(exp.metrics.hard100_unans * 100).toFixed(1)}% (${exp.duration_sec}s)`);
    await window.loadFlywheelStudio();
    $("diffExpB").value = exp.exp_id;
    await loadExperimentDiff();
  } catch (err) {
    toast(`实验运行失败：${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = "⚡ 立即在线跑一轮飞轮实验";
  }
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
    <div class="diff-box"><div class="kpi-label">强干扰证据召回变化</div><div class="kpi-value">${(d.exp_b.metrics.hard100_recall * 100).toFixed(1)}%</div><div class="kpi-sub">较 A：${fmtD(d.deltas.recall_delta)}</div></div>
    <div class="diff-box"><div class="kpi-label">无答案拒答率变化</div><div class="kpi-value">${(d.exp_b.metrics.hard100_unans * 100).toFixed(1)}%</div><div class="kpi-sub">较 A：${fmtD(d.deltas.unans_delta)}</div></div>
    <div class="diff-box"><div class="kpi-label">净修复题数 (Wins)</div><div class="kpi-value" style="color:var(--emerald)">+${d.counts.wins} 题</div><div class="kpi-sub">从错变对</div></div>
    <div class="diff-box"><div class="kpi-label">发生退化 / 顽固错题</div><div class="kpi-value" style="color:${d.counts.regressions ? "var(--rose)" : "var(--text)"}">${d.counts.regressions} / ${d.counts.still_failing}</div><div class="kpi-sub">错题净变：${fmtD(d.deltas.failures_delta, true)}</div></div>
  `;
  renderErrorHeatmap(d.heatmap || {});
  renderDiffCases(d);
}

function renderErrorHeatmap(hm) {
  const cats = Object.keys(hm);
  const ftypes = ["recall_miss", "rerank_drop", "gate_over_abstain", "unanswerable_false_positive"];
  const flbl = { recall_miss: "召回漏检", rerank_drop: "精排跌落", gate_over_abstain: "门控误拒", unanswerable_false_positive: "无答案幻觉" };
  if (!cats.length) {
    $("errorHeatmapBox").innerHTML = `<div class="item-box" style="color:var(--emerald);background:var(--emerald-soft)">🎉 实验 B 在当前错误分类矩阵中 0 失误！</div>`;
    return;
  }
  $("errorHeatmapBox").innerHTML = `
    <table class="heatmap-tbl">
      <thead><tr><th>问题类别 \\ 失败阶段</th>${ftypes.map((t) => `<th>${flbl[t]}</th>`).join("")}</tr></thead>
      <tbody>
        ${cats.map((c) => `<tr><th style="text-align:left">${esc(c)}</th>${ftypes.map((t) => {
          const n = (hm[c] && hm[c][t]) || 0;
          const bg = n === 0 ? "#f8fafc" : (n >= 3 ? "#fecdd3" : "#ffedd5");
          const col = n === 0 ? "#94a3b8" : (n >= 3 ? "#be123c" : "#c2410c");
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
    <div class="item-box" style="padding:8px 10px">
      <div class="row" style="justify-content:space-between">
        <div class="row"><span class="pill ${cls}">${badge}</span><span class="pill">${esc(c.category)}</span><span class="pill pill-amber">${esc(c.failure_type)}</span></div>
        <button class="btn btn-sm" onclick="jumpTestQuestion(${JSON.stringify(c.question).replace(/"/g, "&quot;")})">去沙盒复现 →</button>
      </div>
      <div style="font-size:12.5px;margin-top:4px">${esc(c.question)}</div>
    </div>
  `).join("");
  $("diffCasesBox").innerHTML =
    (d.regressions.length ? mkList(d.regressions, "❌ 退化", "pill-rose") : "") +
    (d.still_failing.length ? mkList(d.still_failing, "⚠️ 顽固难例", "pill-amber") : "") +
    (d.wins.length ? mkList(d.wins, "✅ 修复成功", "pill-green") : "") ||
    `<div style="color:var(--muted);font-size:12.5px">两个实验在逐题表现上完全一致。</div>`;
}

function renderHumanFeedbackList(fb) {
  const items = fb.items || [];
  $("humanFeedbackBox").innerHTML = items.slice(0, 15).map((it) => `
    <div class="item-box" style="padding:8px 10px">
      <div class="row" style="justify-content:space-between">
        <div class="row">
          <span class="pill ${it.rating === "up" ? "pill-green" : "pill-rose"}">${it.rating === "up" ? "👍 准确" : "👎 难例入库"}</span>
          <span class="pill">${esc(it.space_id)}</span>
          ${it.failure_type && it.failure_type !== "pass" ? `<span class="pill pill-amber">${esc(it.failure_type)}</span>` : ""}
        </div>
        <button class="btn btn-sm" onclick="jumpTestQuestion(${JSON.stringify(it.question).replace(/"/g, "&quot;")})">重跑验证</button>
      </div>
      <div style="font-size:12.5px;margin-top:4px">${esc(it.question)}</div>
      ${it.expected_answer ? `<div style="font-size:11.5px;color:var(--emerald);margin-top:2px">期望答案：${esc(it.expected_answer)}</div>` : ""}
    </div>
  `).join("") || `<div style="color:var(--muted);font-size:12px">在「交互与 Trace 瀑布流」页面点击回答下方的 👍 或 👎，即可实时沉淀人类反馈黄金数据集！</div>`;
}
