/* Data Flywheel Studio View: Loop Status, SVG Accuracy Curve, Online Capture Pool & Hard Cases Bank */

import {
  h,
  useState,
  useEffect,
  useMemo,
  sxjStore,
  useSxjStore,
  THEME_COLORS,
  formatDue,
} from "./theme-and-store";

function AccuracyTrendChart(props: { iterations: any[]; wide?: boolean }) {
  const [hoverIdx, setHoverIdx] = useState(-1);
  const rows = props.iterations || [];
  if (rows.length === 0) {
    return h("div", { className: "sxj-muted" }, "暂无迭代评测数据。");
  }

  const W = props.wide ? 680 : 380;
  const H = 172;
  const padL = 34;
  const padR = 16;
  const padT = 18;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const pts = rows.map((r, i) => {
    const x = padL + (rows.length === 1 ? plotW / 2 : (i / (rows.length - 1)) * plotW);
    const val = Math.max(0, Math.min(100, Number(r.recall ?? 0)));
    const y = padT + (1 - val / 100) * plotH;
    return { x, y, val, row: r };
  });

  const linePath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const areaPath =
    `${linePath} L${pts[pts.length - 1].x.toFixed(1)},${(padT + plotH).toFixed(1)} ` +
    `L${pts[0].x.toFixed(1)},${(padT + plotH).toFixed(1)} Z`;

  const active = hoverIdx >= 0 && pts[hoverIdx] ? pts[hoverIdx] : pts[pts.length - 1];

  return h(
    "div",
    null,
    h(
      "div",
      { style: { display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: "6px" } },
      h(
        "div",
        { style: { fontSize: "12px", fontWeight: 600 } },
        active.row.name || active.row.id,
        h(
          "span",
          { style: { marginLeft: "8px", color: "#10b981", fontWeight: 700, fontSize: "14px" } },
          `${active.val.toFixed(1)}%`
        )
      ),
      h("span", { className: "sxj-muted", style: { fontSize: "11px" } }, `失败案例：${active.row.failures ?? 0}`)
    ),
    h(
      "svg",
      { width: "100%", height: H, viewBox: `0 0 ${W} ${H}`, style: { display: "block" } },
      h(
        "defs",
        null,
        h(
          "linearGradient",
          { id: "sxjFwArea", x1: "0", y1: "0", x2: "0", y2: "1" },
          h("stop", { offset: "0%", stopColor: "#6366f1", stopOpacity: 0.36 }),
          h("stop", { offset: "100%", stopColor: "#6366f1", stopOpacity: 0.02 })
        )
      ),
      // Horizontal guide lines
      ...[0, 50, 100].map((v) => {
        const y = padT + (1 - v / 100) * plotH;
        return h(
          "g",
          { key: v },
          h("line", { x1: padL, y1: y, x2: W - padR, y2: y, stroke: "rgba(148,163,184,0.16)", strokeDasharray: "3 3" }),
          h("text", { x: padL - 6, y: y + 3.5, textAnchor: "end", fill: "#94a3b8", fontSize: 10 }, `${v}%`)
        );
      }),
      h("path", { d: areaPath, fill: "url(#sxjFwArea)" }),
      h("path", { d: linePath, fill: "none", stroke: "#818cf8", strokeWidth: 2.4, strokeLinecap: "round", strokeLinejoin: "round" }),
      ...pts.map((p, i) => {
        const isStress = p.row.kind === "stress_300";
        const isActive = active === p;
        const shortLabel =
          p.row.id === "pref_stress_300"
            ? "偏好300"
            : p.row.id === "task_stress_300"
              ? "任务300"
              : p.row.id;
        return h(
          "g",
          {
            key: p.row.id || i,
            style: { cursor: "pointer" },
            onMouseEnter: () => setHoverIdx(i),
            onMouseLeave: () => setHoverIdx(-1),
          },
          isActive
            ? h("circle", { cx: p.x, cy: p.y, r: 8, fill: isStress ? "rgba(16,185,129,0.22)" : "rgba(129,140,248,0.24)" })
            : null,
          h("circle", {
            cx: p.x,
            cy: p.y,
            r: isActive ? 4.8 : 3.6,
            fill: isStress ? "#10b981" : "#818cf8",
            stroke: "#0f172a",
            strokeWidth: 1.5,
          }),
          h(
            "text",
            { x: p.x, y: H - 10, textAnchor: "middle", fill: isActive ? "#e2e8f0" : "#94a3b8", fontSize: 9.5 },
            shortLabel
          )
        );
      })
    )
  );
}

export function FlywheelStudioView(props: { wide?: boolean }) {
  const store = useSxjStore();
  const [poolTab, setPoolTab] = useState("online"); // "online" | "bank"
  const [bankQuery, setBankQuery] = useState("");
  const [actionBusy, setActionBusy] = useState("");
  const [actionMsg, setActionMsg] = useState("");

  useEffect(() => {
    if (!store.flywheel && !store.flywheelLoading) {
      void sxjStore.refreshFlywheel();
    }
  }, []);

  const fw = store.flywheel;
  const pool = fw?.pool || {};
  const openCount = Number(pool.open_count ?? fw?.feedback_stats?.open ?? 0);
  const threshold = Number(pool.threshold ?? 10);
  const pct = Math.min(100, Math.round((openCount / Math.max(threshold, 1)) * 100));
  const iterations: any[] = fw?.iterations || [];
  const bank = fw?.hard_cases_bank || { total: 0, categories: [], samples: [] };
  const onlineCases: any[] = fw?.online_cases || [];
  const diagnoses: any[] = fw?.recent_diagnoses || [];

  const filteredBank = useMemo(() => {
    const q = bankQuery.trim().toLowerCase();
    const list: any[] = bank.samples || [];
    if (!q) return list;
    return list.filter(
      (c) =>
        String(c.question || "").toLowerCase().includes(q) ||
        String(c.category || "").toLowerCase().includes(q)
    );
  }, [bank, bankQuery]);

  const runDiagnose = async () => {
    if (actionBusy) return;
    setActionBusy("diagnose");
    setActionMsg("");
    try {
      const resp = await fetch("/api/suixinji/flywheel/diagnose", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: "{}",
      });
      const json = await resp.json();
      if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
      setActionMsg(json.summary || json.status || "已完成飞轮根因诊断");
      await sxjStore.refreshFlywheel();
    } catch (e: any) {
      setActionMsg(`诊断失败：${e?.message || e}`);
    } finally {
      setActionBusy("");
    }
  };

  const runReplay = async () => {
    if (actionBusy) return;
    setActionBusy("replay");
    setActionMsg("");
    try {
      const resp = await fetch("/api/suixinji/flywheel/replay", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ limit: 10, auto_resolve: false }),
      });
      const json = await resp.json();
      if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
      setActionMsg(`回放完成：检查 ${json.checked ?? 0} 题，通过 ${json.passed ?? 0} 题`);
      await sxjStore.refreshFlywheel();
    } catch (e: any) {
      setActionMsg(`回放失败：${e?.message || e}`);
    } finally {
      setActionBusy("");
    }
  };

  const stages = [
    { step: "01", title: "在线捕获", desc: "标错/红灯/超时自动入池", color: "#6366f1" },
    { step: "02", title: "AI 根因诊断", desc: `满 ${threshold} 条自动归类`, color: "#8b5cf6" },
    { step: "03", title: "题库回放", desc: `${bank.total || 142} 题防回归`, color: "#06b6d4" },
    { step: "04", title: "门禁迭代", desc: "99.0% 偏好 · 98.7% 任务", color: "#10b981" },
  ];

  return h(
    "div",
    null,
    // 1. Flywheel Loop Hero + Pool Threshold Meter + Actions
    h(
      "div",
      {
        className: "sxj-card",
        style: {
          background: "linear-gradient(135deg, rgba(99,102,241,0.10) 0%, rgba(16,185,129,0.06) 100%)",
          borderColor: "rgba(99,102,241,0.32)",
        },
      },
      h(
        "div",
        { className: "sxj-section-title" },
        h("span", null, "数据飞轮 · 自进化闭环"),
        h(
          "div",
          { style: { display: "flex", gap: "6px" } },
          h(
            "button",
            { className: "sxj-btn-primary", disabled: Boolean(actionBusy), onClick: () => void runDiagnose() },
            actionBusy === "diagnose" ? "诊断中…" : "AI 根因诊断"
          ),
          h(
            "button",
            { className: "sxj-btn-ghost", disabled: Boolean(actionBusy), onClick: () => void runReplay() },
            actionBusy === "replay" ? "回放中…" : "回放验证"
          )
        )
      ),
      // 4-stage pipeline grid
      h(
        "div",
        {
          style: {
            display: "grid",
            gridTemplateColumns: props.wide ? "repeat(4, minmax(0, 1fr))" : "repeat(2, minmax(0, 1fr))",
            gap: "8px",
            marginBottom: "12px",
          },
        },
        ...stages.map((st) =>
          h(
            "div",
            {
              key: st.step,
              style: {
                borderRadius: "9px",
                padding: "8px 10px",
                background: "rgba(15,23,42,0.28)",
                border: `1px solid ${st.color}44`,
              },
            },
            h(
              "div",
              { style: { display: "flex", alignItems: "center", gap: "6px", marginBottom: "2px" } },
              h("span", { style: { fontSize: "10px", fontWeight: 700, color: st.color } }, st.step),
              h("span", { style: { fontWeight: 600, fontSize: "12px" } }, st.title)
            ),
            h("div", { className: "sxj-muted", style: { fontSize: "11px" } }, st.desc)
          )
        )
      ),
      // Threshold progress bar
      h(
        "div",
        null,
        h(
          "div",
          { style: { display: "flex", justifyContent: "space-between", fontSize: "11.5px", marginBottom: "4px" } },
          h("span", null, `在线待诊断水位：${openCount} / ${threshold} 条`),
          h("span", { className: "sxj-muted" }, openCount >= threshold ? "已达触发阈值" : `还差 ${Math.max(0, threshold - openCount)} 条自动触发`)
        ),
        h(
          "div",
          { style: { height: "7px", borderRadius: "999px", background: "rgba(148,163,184,0.18)", overflow: "hidden" } },
          h("div", {
            style: {
              width: `${Math.max(openCount > 0 ? 6 : 0, pct)}%`,
              height: "100%",
              borderRadius: "999px",
              background: "linear-gradient(90deg, #6366f1, #06b6d4, #10b981)",
              transition: "width 250ms ease",
            },
          })
        )
      ),
      actionMsg ? h("div", { style: { marginTop: "8px", fontSize: "12px", color: "#10b981" } }, actionMsg) : null
    ),

    store.flywheelError
      ? h("div", { className: "sxj-card", style: { color: "#f43f5e" } }, store.flywheelError)
      : null,

    // 2. Accuracy Evolution SVG Curve
    h(
      "div",
      { className: "sxj-card" },
      h(
        "div",
        { className: "sxj-section-title" },
        h("span", null, "飞轮迭代准确率跃迁曲线"),
        h("span", { className: "sxj-muted", style: { fontSize: "11px" } }, "iter0 → iter5 + 600 题专项压测")
      ),
      h(AccuracyTrendChart, { iterations, wide: props.wide })
    ),

    // 3. Latest AI Diagnosis (if any)
    diagnoses.length > 0
      ? h(
          "div",
          { className: "sxj-card" },
          h(
            "div",
            { className: "sxj-section-title" },
            h("span", null, "最近一次 AI 根因诊断"),
            h("span", { className: "sxj-muted", style: { fontSize: "11px" } }, formatDue(diagnoses[0].created_at || ""))
          ),
          h("div", { style: { fontSize: "12.5px", marginBottom: "6px" } }, diagnoses[0].summary || JSON.stringify(diagnoses[0]).slice(0, 260))
        )
      : null,

    // 4. Evolution Pool Explorer (Online Cases vs 142 Hard Bank)
    h(
      "div",
      { className: "sxj-card" },
      h(
        "div",
        { className: "sxj-section-title" },
        h("span", null, "进化池数据明细"),
        h(
          "div",
          { style: { display: "flex", gap: "5px" } },
          h(
            "button",
            { className: `sxj-chip ${poolTab === "online" ? "active" : ""}`, onClick: () => setPoolTab("online") },
            `在线捕捉 (${onlineCases.length})`
          ),
          h(
            "button",
            { className: `sxj-chip ${poolTab === "bank" ? "active" : ""}`, onClick: () => setPoolTab("bank") },
            `硬核题库 (${bank.total || 0})`
          )
        )
      ),
      poolTab === "online"
        ? onlineCases.length === 0
          ? h(
              "div",
              { className: "sxj-muted", style: { padding: "10px 0" } },
              "当前在线捕捉池为空——在「查记忆」标签中点 👎 标错，或遇到低分拒答/超时时会自动进入此池。"
            )
          : h(
              "div",
              { style: { display: "flex", flexDirection: "column", gap: "7px" } },
              ...onlineCases.slice(0, 20).map((c: any, idx: number) =>
                h(
                  "div",
                  {
                    key: c.id || idx,
                    style: {
                      padding: "8px 10px",
                      borderRadius: "8px",
                      background: "rgba(148,163,184,0.06)",
                      border: "1px solid rgba(148,163,184,0.14)",
                    },
                  },
                  h(
                    "div",
                    { style: { display: "flex", justifyContent: "space-between", gap: "6px", marginBottom: "3px" } },
                    h("span", { style: { fontWeight: 600, fontSize: "12.5px" } }, c.question || "(未记录问题)"),
                    h(
                      "span",
                      {
                        className: "sxj-badge",
                        style: {
                          background: c.rating === "up" ? "rgba(16,185,129,0.18)" : "rgba(244,63,94,0.18)",
                          color: c.rating === "up" ? "#10b981" : "#f43f5e",
                        },
                      },
                      c.source || c.rating || "case"
                    )
                  ),
                  c.observed_summary ? h("div", { className: "sxj-muted", style: { fontSize: "11.5px" } }, c.observed_summary.slice(0, 120)) : null
                )
              )
            )
        : h(
            "div",
            null,
            // Category pills
            h(
              "div",
              { style: { display: "flex", gap: "6px", flexWrap: "wrap", marginBottom: "8px" } },
              ...(bank.categories || []).slice(0, 8).map((cat: any, idx: number) =>
                h(
                  "span",
                  {
                    key: cat.name,
                    onClick: () => setBankQuery(cat.name),
                    style: {
                      cursor: "pointer",
                      fontSize: "11px",
                      padding: "2px 8px",
                      borderRadius: "999px",
                      background: `${THEME_COLORS[idx % THEME_COLORS.length]}22`,
                      color: THEME_COLORS[idx % THEME_COLORS.length],
                      border: `1px solid ${THEME_COLORS[idx % THEME_COLORS.length]}44`,
                    },
                  },
                  `${cat.name} · ${cat.count}`
                )
              )
            ),
            h("input", {
              className: "sxj-input",
              value: bankQuery,
              onChange: (e: any) => setBankQuery(e.target.value),
              placeholder: "搜索硬核题库关键词或题型…",
              style: { marginBottom: "8px" },
            }),
            h(
              "div",
              { style: { display: "flex", flexDirection: "column", gap: "6px", maxHeight: "260px", overflowY: "auto" } },
              ...filteredBank.slice(0, 30).map((c: any, idx: number) =>
                h(
                  "div",
                  {
                    key: c.id || idx,
                    style: {
                      padding: "7px 9px",
                      borderRadius: "8px",
                      background: "rgba(148,163,184,0.05)",
                      border: "1px solid rgba(148,163,184,0.12)",
                      display: "flex",
                      justifyContent: "space-between",
                      gap: "8px",
                      alignItems: "center",
                    },
                  },
                  h("span", { style: { fontSize: "12px" } }, c.question),
                  h("span", { className: "sxj-badge", style: { flexShrink: 0 } }, c.category)
                )
              )
            )
          )
    )
  );
}
