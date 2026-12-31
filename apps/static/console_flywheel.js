// 评测趋势、自动错题池诊断与 A/B 实验对比视图
let _evolutionFilter = "all";

window.loadFlywheelStudio = async function () {
  const [fw, exps, fb, pool] = await Promise.all([
    api("/api/flywheel"),
    api("/api/flywheel/experiments"),
    api("/api/feedback"),
    api("/api/flywheel/pool"),
  ]);
  state.flywheel = fw;
  state.experiments = exps;
  state.flywheelPool = pool;
  state.flywheelFeedback = fb;
  renderFlywheelPoolPanel(pool);
  renderEvolutionPoolList();
  renderFlywheelKPIs(fw, fb);
  renderFlywheelTrendSvg(fw.iterations || []);
  populateExperimentSelectors(exps);
  renderHumanFeedbackList(fb);
  await loadExperimentDiff();
};

function setEvolutionPoolFilter(mode) {
  _evolutionFilter = mode || "all";
  document.querySelectorAll("#evolutionPoolFilter .filter-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.filter === _evolutionFilter);
  });
  renderEvolutionPoolList();
}

function renderEvolutionPoolList() {
  const box = $("evolutionPoolList");
  if (!box) return;
  const kw = ($("evolutionPoolSearch")?.value || "").trim().toLowerCase();
  const hardCases = ((state.flywheel && state.flywheel.hard_cases) || []).map((c) => ({
    origin: "bank",
    status: c.status === "resolved" ? "resolved" : "open",
    question: c.question || "",
    category: c.category || c.dataset || "hard_case",
    dataset: c.dataset || "",
    failure_type: c.failure_type || "unknown",
    discovered_in: c.discovered_in || "",
    resolved_in: c.resolved_in || "",
    last_seen_in: c.last_seen_in || "",
    expected_answer: "",
    case_id: c.case_key || "",
    hit_count: 1,
  }));
  const onlineCases = ((state.flywheelFeedback && state.flywheelFeedback.items) || []).map((it) => ({
    origin: "online",
    status: it.status === "resolved" ? "resolved" : "open",
    question: it.question || "",
    category: it.space_id || "online",
    dataset: it.source || "human_feedback",
    failure_type: it.failure_type || "unclassified",
    discovered_in: (it.created_at || "").slice(0, 10),
    resolved_in: it.status === "resolved" ? ((it.resolved_at || it.updated_at || it.created_at || "").slice(0, 10)) : "",
    last_seen_in: (it.last_seen_at || "").slice(0, 10),
    expected_answer: it.expected_answer || "",
    case_id: it.case_id || "",
    hit_count: Number(it.hit_count || 1),
    rating: it.rating || "down",
  }));

  const flbl = {
    recall_miss: "召回漏检",
    rerank_drop: "精排跌落",
    gate_over_abstain: "门控误拒",
    unanswerable_false_positive: "无答案幻觉",
    http_error: "接口异常",
    pass: "人工通过",
  };
  const srcLbl = {
    human_down: "线上·人工标错",
    human_up: "线上·人工准确",
    auto_low_conf: "线上·红灯弃答",
    auto_error: "线上·接口异常",
  };

  let all = [...onlineCases, ...hardCases];
  if (_evolutionFilter === "open") all = all.filter((x) => x.status === "open");
  else if (_evolutionFilter === "resolved") all = all.filter((x) => x.status === "resolved");
  else if (_evolutionFilter === "online") all = all.filter((x) => x.origin === "online");

  if (kw) {
    all = all.filter((x) =>
      `${x.question} ${x.category} ${x.dataset} ${x.failure_type} ${x.discovered_in} ${x.resolved_in} ${x.expected_answer}`
        .toLowerCase()
        .includes(kw)
    );
  }
  // Put open cases first so actionable evolution items are immediately visible at the top.
  all.sort((a, b) => (a.status === b.status ? 0 : a.status === "open" ? -1 : 1));

  if ($("evolutionPoolCount")) {
    const openCnt = all.filter((x) => x.status === "open").length;
    const resCnt = all.length - openCnt;
    $("evolutionPoolCount").textContent = `共 ${all.length} 条（待攻克 ${openCnt} · 已攻克 ${resCnt}）`;
  }

  box.innerHTML = all.slice(0, 60).map((it) => {
    const isOpen = it.status === "open";
    const life = it.origin === "bank"
      ? (isOpen ? `发现于 ${it.discovered_in || "-"} · 待攻克` : `${it.discovered_in || "-"} 发现 → ${it.resolved_in || "-"} 攻克`)
      : (isOpen ? `入池 ${it.discovered_in} · 待处理` : `已归档 ${it.resolved_in}`);
    const originTag = it.origin === "online"
      ? `<span class="tag tag-plum">${esc(srcLbl[it.dataset] || "线上反馈")}</span>`
      : `<span class="tag">${esc(it.dataset || "自动挖掘")}</span>`;
    return `
      <div class="entry-card">
        <div class="row-between" style="flex-wrap:wrap;gap:6px">
          <div class="row" style="flex-wrap:wrap;gap:4px">
            <span class="tag ${isOpen ? "tag-brick" : "tag-teal"}">${isOpen ? "待攻克" : "已攻克"}</span>
            ${originTag}
            <span class="tag">${esc(it.category)}</span>
            <span class="tag tag-ochre">${esc(flbl[it.failure_type] || it.failure_type)}</span>
            <span class="tag tag-mono">${esc(life)}</span>
            ${it.hit_count > 1 ? `<span class="tag tag-mono">×${it.hit_count}</span>` : ""}
          </div>
          <div class="row" style="gap:4px">
            <button class="btn btn-sm btn-ghost" onclick="jumpTestQuestion(${JSON.stringify(it.question).replace(/"/g, "&quot;")})">去复现 →</button>
            ${it.origin === "online" && it.rating === "down" ? `<button class="btn btn-sm btn-ghost" onclick="toggleCaseResolved('${esc(it.case_id)}', ${isOpen ? "true" : "false"})">${isOpen ? "归档" : "重开"}</button>` : ""}
          </div>
        </div>
        <div style="font-size:12.5px;margin-top:5px;color:var(--ink)">${esc(it.question)}</div>
        ${it.expected_answer ? `<div style="font-size:11.5px;color:var(--teal);margin-top:3px">期望：${esc(it.expected_answer)}</div>` : ""}
      </div>
    `;
  }).join("") + (all.length > 60 ? `<div style="text-align:center;font-size:12px;color:var(--ink-muted);padding:6px">已展示前 60 条（共 ${all.length} 条），可用搜索框筛选更多</div>` : "")
    || `<div class="empty-state">当前筛选条件下暂无进化池数据</div>`;
}

function renderFlywheelPoolPanel(pool) {
  if (!pool) return;
  const sel = $("poolThresholdSel");
  if (sel) sel.value = String(pool.threshold || 10);
  const chk = $("poolAutoCaptureChk");
  if (chk) chk.checked = pool.auto_capture !== false;

  const thr = Math.max(1, Number(pool.threshold || 10));
  const undiag = Number(pool.undiagnosed_count || 0);
  const openN = Number(pool.open_count || 0);
  const pct = Math.min(100, Math.round((undiag / thr) * 100));
  const src = pool.source_counts || {};
  const barCol = undiag >= thr ? "var(--brick)" : (undiag >= Math.ceil(thr * 0.6) ? "var(--ochre)" : "var(--teal)");

  if ($("flywheelPoolBar")) {
    $("flywheelPoolBar").innerHTML = `
      <div class="entry-card" style="background:var(--surface-subtle)">
        <div class="row-between" style="margin-bottom:6px">
          <div class="row" style="gap:8px;flex-wrap:wrap">
            <strong style="font-size:13px">待诊断新错题：${undiag} / ${thr} 条</strong>
            <span class="tag ${openN ? "tag-ochre" : "tag-teal"}">待处理池 ${openN} 条</span>
            <span class="tag">已解决 ${pool.resolved_count || 0} 条</span>
            ${src.human_down ? `<span class="tag tag-brick">人工标错 ${src.human_down}</span>` : ""}
            ${src.auto_low_conf ? `<span class="tag tag-ochre">自动·红灯弃答 ${src.auto_low_conf}</span>` : ""}
            ${src.auto_error ? `<span class="tag tag-brick">自动·接口异常 ${src.auto_error}</span>` : ""}
            ${pool.diagnosing ? `<span class="tag tag-plum">正在生成诊断单…</span>` : ""}
          </div>
          <span style="font-size:11.5px;color:var(--ink-muted)">${undiag >= thr ? "已达阈值，触发自动诊断" : `再累积 ${Math.max(0, thr - undiag)} 条将自动触发诊断`}</span>
        </div>
        <div style="height:7px;background:var(--border);border-radius:999px;overflow:hidden">
          <div style="width:${pct}%;height:100%;background:${barCol};transition:width .25s"></div>
        </div>
      </div>
    `;
  }

  const diag = pool.latest_diagnosis;
  if ($("poolDiagnosisBox")) {
    if (!diag) {
      $("poolDiagnosisBox").innerHTML = `<div class="empty-state">暂无错因诊断单。错题池满 ${thr} 条时会自动生成，也可点右上角「立即诊断」。</div>`;
    } else {
      const trigLbl = diag.trigger === "auto_threshold" ? "池满自动触发" : "手动触发";
      const clustersHtml = (diag.clusters || []).map((c) => `
        <div class="entry-card">
          <div class="row-between">
            <strong style="font-size:12.5px">${esc(c.cause || "未知根因")}</strong>
            <span class="tag tag-ochre">${esc(c.count || 0)} 题</span>
          </div>
          <div style="font-size:12px;color:var(--ink-secondary);margin-top:4px">${esc(c.why || "")}</div>
          <div style="font-size:12px;color:var(--teal);margin-top:4px">建议：${esc(c.general_fix || "")}</div>
        </div>
      `).join("");
      const actsHtml = (diag.priority_actions || []).length
        ? `<div class="entry-card" style="background:var(--surface-subtle)"><strong style="font-size:12px">优先落地动作</strong><ol style="margin:6px 0 0 18px;font-size:12px;color:var(--ink-secondary)">${diag.priority_actions.map((a) => `<li>${esc(a)}</li>`).join("")}</ol></div>`
        : "";
      $("poolDiagnosisBox").innerHTML = `
        <div class="entry-card" style="border-color:var(--teal-border);background:var(--teal-soft)">
          <div class="row-between">
            <strong style="font-size:13px;color:var(--ink)">${esc(diag.headline || "错因诊断已完成")}</strong>
            <span class="tag tag-teal">${trigLbl} · ${diag.open_cases_analyzed || 0} 题</span>
          </div>
          <div style="font-size:11px;color:var(--ink-muted);margin-top:4px">${esc((diag.created_at || "").slice(0, 19).replace("T", " "))}</div>
        </div>
        ${clustersHtml}
        ${actsHtml}
      `;
    }
  }

  if ($("poolReplayBox") && !$("poolReplayBox").dataset.hasResult) {
    $("poolReplayBox").innerHTML = `<div class="empty-state">点击右上角「一键重跑错题池」，将对当前 ${openN} 条待处理错题实时复测并对比结果。</div>`;
  }
}

async function updatePoolConfig() {
  const threshold = Number($("poolThresholdSel")?.value || 10);
  const auto_capture = Boolean($("poolAutoCaptureChk")?.checked);
  const res = await api("/api/flywheel/pool/config", {
    method: "POST",
    body: JSON.stringify({ threshold, auto_capture }),
  });
  renderFlywheelPoolPanel(res.pool);
  toast(`已更新：满 ${threshold} 条自动诊断，自动捕获${auto_capture ? "已开启" : "已关闭"}`);
}

async function runPoolDiagnosisNow() {
  const btn = $("btnRunDiagnosis");
  if (btn) { btn.disabled = true; btn.textContent = "诊断中…"; }
  try {
    const res = await api("/api/flywheel/diagnose", { method: "POST" });
    if (res.status === "empty") {
      toast("当前没有待处理的错题，无需诊断");
    } else {
      toast("已生成最新错因诊断单");
    }
    renderFlywheelPoolPanel(res.pool);
  } catch (err) {
    toast("诊断失败：" + err.message);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "立即诊断"; }
  }
}

async function runPoolReplayNow() {
  const btn = $("btnReplayPool");
  const autoResolve = Boolean($("poolAutoResolveChk")?.checked);
  if (btn) { btn.disabled = true; btn.textContent = "批量重跑中…"; }
  try {
    const res = await api("/api/flywheel/replay", {
      method: "POST",
      body: JSON.stringify({ limit: 20, auto_resolve: autoResolve }),
    });
    const box = $("poolReplayBox");
    if (box) {
      box.dataset.hasResult = "1";
      if (!res.total) {
        box.innerHTML = `<div class="empty-state">当前待处理错题池为空。</div>`;
      } else {
        const head = `<div class="entry-card" style="background:var(--surface-subtle)">
          <div class="row-between">
            <strong style="font-size:12.5px">重跑 ${res.total} 题：通过 ${res.passed} · 仍失败 ${res.still_failing}</strong>
            ${res.resolved_now ? `<span class="tag tag-teal">自动归档 ${res.resolved_now} 题</span>` : ""}
          </div>
        </div>`;
        const rows = (res.results || []).map((r) => `
          <div class="entry-card">
            <div class="row-between">
              <div class="row">
                <span class="tag ${r.passed ? "tag-teal" : "tag-brick"}">${r.passed ? "通过" : "仍失败"}</span>
                <span class="tag tag-mono">${esc(r.status || "")}</span>
                ${r.confidence_band ? `<span class="tag">${esc(r.confidence_band)}</span>` : ""}
              </div>
              <button class="btn btn-sm btn-ghost" onclick="jumpTestQuestion(${JSON.stringify(r.question).replace(/"/g, "&quot;")})">查看</button>
            </div>
            <div style="font-size:12.5px;margin-top:4px">${esc(r.question)}</div>
            ${r.answer ? `<div style="font-size:11.5px;color:var(--ink-secondary);margin-top:3px">${esc(r.answer.slice(0, 120))}</div>` : ""}
          </div>
        `).join("");
        box.innerHTML = head + rows;
      }
    }
    if (res.pool) renderFlywheelPoolPanel(res.pool);
    const fb = await api("/api/feedback");
    state.flywheelFeedback = fb;
    renderHumanFeedbackList(fb);
    renderEvolutionPoolList();
    toast(`批量重跑完成：${res.passed}/${res.total} 通过`);
  } catch (err) {
    toast("批量重跑失败：" + err.message);
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "一键重跑错题池"; }
  }
}

async function toggleCaseResolved(caseId, resolved) {
  const res = await api(`/api/flywheel/pool/${encodeURIComponent(caseId)}/resolve`, {
    method: "POST",
    body: JSON.stringify({ resolved }),
  });
  if (res.pool) renderFlywheelPoolPanel(res.pool);
  const fb = await api("/api/feedback");
  state.flywheelFeedback = fb;
  renderHumanFeedbackList(fb);
  renderEvolutionPoolList();
  toast(resolved ? "已归档为已解决" : "已重新放回待处理错题池");
}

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
  const srcLabels = {
    human_down: ["👎 人工标错", "tag-brick"],
    human_up: ["👍 准确", "tag-teal"],
    auto_low_conf: ["自动·红灯弃答", "tag-ochre"],
    auto_error: ["自动·接口异常", "tag-brick"],
  };
  $("humanFeedbackBox").innerHTML = items.slice(0, 20).map((it) => {
    const [srcTxt, srcCls] = srcLabels[it.source] || (it.rating === "up" ? ["👍 准确", "tag-teal"] : ["👎 难例", "tag-brick"]);
    const isOpen = it.status === "open_golden_case";
    const rp = it.last_replay;
    return `
    <div class="entry-card">
      <div class="row-between">
        <div class="row" style="flex-wrap:wrap;gap:4px">
          <span class="tag ${srcCls}">${srcTxt}</span>
          ${it.hit_count > 1 ? `<span class="tag tag-mono">×${it.hit_count}</span>` : ""}
          ${isOpen ? `<span class="tag tag-ochre">待处理</span>` : `<span class="tag tag-teal">已解决</span>`}
          ${rp ? `<span class="tag ${rp.passed ? "tag-teal" : "tag-brick"}">${rp.passed ? "重跑通过" : "重跑未过"}</span>` : ""}
        </div>
        <div class="row" style="gap:4px">
          <button class="btn btn-sm btn-ghost" onclick="jumpTestQuestion(${JSON.stringify(it.question).replace(/"/g, "&quot;")})">重跑</button>
          ${it.rating === "down" ? `<button class="btn btn-sm btn-ghost" onclick="toggleCaseResolved('${esc(it.case_id)}', ${isOpen ? "true" : "false"})">${isOpen ? "归档" : "重开"}</button>` : ""}
        </div>
      </div>
      <div style="font-size:12.5px;margin-top:5px">${esc(it.question)}</div>
      ${it.expected_answer ? `<div style="font-size:11.5px;color:var(--teal);margin-top:3px">期望：${esc(it.expected_answer)}</div>` : ""}
    </div>
  `;
  }).join("") || `<div class="empty-state">在「问答与记录」页给回答点 👍 或 👎，或触发低分红灯弃答后会自动沉淀到这里</div>`;
}
