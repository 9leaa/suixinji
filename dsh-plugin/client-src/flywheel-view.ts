/* Simplified, intuitive Data Flywheel view (human-readable Chinese labels, visual-first) */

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

const CATEGORY_ZH: Record<string, string> = {
  single_fact: "单事实核查",
  daily_notes: "日常记录",
  multi_evidence: "多证据推理",
  state_history: "状态演变",
  unanswerable: "无依据拒答",
  task_state_quadrant: "任务四象限",
  other: "其他题型",
};

function AccuracyTrendChart(props: { iterations: any[]; wide?: boolean }) {
  const [hoverIdx, setHoverIdx] = useState(-1);
  const rows = props.iterations || [];
  if (rows.length === 0) {
    return h("div", { className: "sxj-muted" }, "暂无迭代评测数据");
  }

  const W = props.wide ? 700 : 380;
  const H = 186;
  const padL = 34;
  const padR = 18;
  const padT = 20;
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
      { style: { display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: "8px" } },
      h(
        "div",
        { style: { display: "flex", alignItems: "baseline", gap: "8px" } },
        h("span", { style: { fontSize: "22px", fontWeight: 700, color: "#10b981", letterSpacing: "-0.02em" } }, `${active.val.toFixed(1)}%`),
        h("span", { className: "sxj-muted", style: { fontSize: "12px" } }, active.row.name || active.row.id)
      ),
      h("span", { className: "sxj-muted", style: { fontSize: "11.5px" } }, `未通过 ${active.row.failures ?? 0} 题`)
    ),
    h(
      "svg",
      { width: "100%", height: H, viewBox: `0 0 ${W} ${H}`, style: { display: "block" } },
      h(
        "defs",
        null,
        h(
          "linearGradient",
          { id: "sxjFwAreaV3", x1: "0", y1: "0", x2: "0", y2: "1" },
          h("stop", { offset: "0%", stopColor: "#6366f1", stopOpacity: 0.34 }),
          h("stop", { offset: "100%", stopColor: "#6366f1", stopOpacity: 0.0 })
        )
      ),
      ...[0, 50, 100].map((v) => {
        const y = padT + (1 - v / 100) * plotH;
        return h(
          "g",
          { key: v },
          h("line", { x1: padL, y1: y, x2: W - padR, y2: y, stroke: "rgba(148,163,184,0.13)", strokeDasharray: "3 3" }),
          h("text", { x: padL - 6, y: y + 3.5, textAnchor: "end", fill: "#94a3b8", fontSize: 10 }, `${v}%`)
        );
      }),
      h("path", { d: areaPath, fill: "url(#sxjFwAreaV3)" }),
      h("path", { d: linePath, fill: "none", stroke: "#818cf8", strokeWidth: 2.5, strokeLinecap: "round", strokeLinejoin: "round" }),
      ...pts.map((p, i) => {
        const isStress = p.row.kind === "stress_300";
        const isActive = active === p;
        const shortLabel =
          p.row.id === "pref_stress_300"
            ? "偏好300"
            : p.row.id === "task_stress_300"
              ? "任务300"
              : p.row.id.replace("iter", "V");
        return h(
          "g",
          {
            key: p.row.id || i,
            style: { cursor: "pointer" },
            onMouseEnter: () => setHoverIdx(i),
            onMouseLeave: () => setHoverIdx(-1),
          },
          isActive ? h("circle", { cx: p.x, cy: p.y, r: 9, fill: isStress ? "rgba(16,185,129,0.22)" : "rgba(129,140,248,0.24)" }) : null,
          h("circle", {
            cx: p.x,
            cy: p.y,
            r: isActive ? 4.8 : 3.5,
            fill: isStress ? "#10b981" : "#818cf8",
            stroke: "#0f172a",
            strokeWidth: 1.5,
          }),
          h("text", { x: p.x, y: H - 10, textAnchor: "middle", fill: isActive ? "#f1f5f9" : "#94a3b8", fontSize: 10 }, shortLabel)
        );
      })
    )
  );
}

export function FlywheelStudioView(props: { wide?: boolean }) {
  const store = useSxjStore();
  const [poolTab, setPoolTab] = useState("online");
  const [activeCat, setActiveCat] = useState("ALL");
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
    const list: any[] = bank.samples || [];
    if (activeCat === "ALL") return list;
    return list.filter((c) => String(c.category || "") === activeCat);
  }, [bank, activeCat]);

  const runAction = async (kind: "diagnose" | "replay") => {
    if (actionBusy) return;
    setActionBusy(kind);
    setActionMsg("");
    try {
      const url = kind === "diagnose" ? "/api/suixinji/flywheel/diagnose" : "/api/suixinji/flywheel/replay";
      const body = kind === "diagnose" ? "{}" : JSON.stringify({ limit: 10, auto_resolve: false });
      const resp = await fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body,
      });
      const json = await resp.json();
      if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
      setActionMsg(
        kind === "diagnose"
          ? json.summary || "已完成飞轮根因诊断"
          : `回放完成：检查 ${json.checked ?? 0} 题，通过 ${json.passed ?? 0} 题`
      );
      await sxjStore.refreshFlywheel();
    } catch (e: any) {
      setActionMsg(`操作失败：${e?.message || e}`);
    } finally {
      setActionBusy("");
    }
  };

  return h(
    "div",
    null,
    // 1. Clean Hero Chart Card
    h(
      "div",
      { className: "sxj-card" },
      h(
        "div",
        { className: "sxj-section-title" },
        h("span", null, "记忆准确率进化曲线"),
        h("span", { className: "sxj-muted", style: { fontSize: "11.5px" } }, "偏好 99.0% · 任务 98.7%")
      ),
      h(AccuracyTrendChart, { iterations, wide: props.wide })
    ),

    // 2. Minimal Pool Progress + 2 Actions
    h(
      "div",
      { className: "sxj-card" },
      h(
        "div",
        { className: "sxj-section-title" },
        h(
          "div",
          null,
          h("span", null, "自进化错题池"),
          h("span", { className: "sxj-muted", style: { marginLeft: "8px", fontSize: "11.5px", fontWeight: 400 } }, `${openCount} / ${threshold} 条自动诊断`)
        ),
        h(
          "div",
          { style: { display: "flex", gap: "6px" } },
          h(
            "button",
            { className: "sxj-btn-primary", disabled: Boolean(actionBusy), onClick: () => void runAction("diagnose") },
            actionBusy === "diagnose" ? "诊断中…" : "AI 诊断"
          ),
          h(
            "button",
            { className: "sxj-btn-ghost", disabled: Boolean(actionBusy), onClick: () => void runAction("replay") },
            actionBusy === "replay" ? "校验中…" : "回放校验"
          )
        )
      ),
      h(
        "div",
        { style: { height: "6px", borderRadius: "999px", background: "rgba(148,163,184,0.16)", overflow: "hidden" } },
        h("div", {
          style: {
            width: `${Math.max(openCount > 0 ? 8 : 0, pct)}%`,
            height: "100%",
            borderRadius: "999px",
            background: "linear-gradient(90deg, #6366f1, #06b6d4, #10b981)",
            transition: "width 240ms ease",
          },
        })
      ),
      actionMsg ? h("div", { style: { marginTop: "8px", fontSize: "12px", color: "#10b981" } }, actionMsg) : null,
      diagnoses.length > 0
        ? h(
            "div",
            { style: { marginTop: "10px", paddingTop: "9px", borderTop: "1px dashed rgba(148,163,184,0.18)", fontSize: "12px" } },
            h("span", { className: "sxj-muted", style: { marginRight: "6px" } }, `最新诊断 (${formatDue(diagnoses[0].created_at || "")})：`),
            diagnoses[0].summary || ""
          )
        : null
    ),

    store.flywheelError ? h("div", { className: "sxj-card", style: { color: "#f43f5e" } }, store.flywheelError) : null,

    // 3. Clean Pool Explorer
    h(
      "div",
      { className: "sxj-card" },
      h(
        "div",
        { className: "sxj-section-title" },
        h("span", null, "进化样本"),
        h(
          "div",
          { style: { display: "flex", gap: "5px" } },
          h("button", { className: `sxj-chip ${poolTab === "online" ? "active" : ""}`, onClick: () => setPoolTab("online") }, `在线捕捉 (${onlineCases.length})`),
          h("button", { className: `sxj-chip ${poolTab === "bank" ? "active" : ""}`, onClick: () => setPoolTab("bank") }, `压测题库 (${bank.total || 0})`)
        )
      ),
      poolTab === "online"
        ? onlineCases.length === 0
          ? h("div", { className: "sxj-muted", style: { padding: "8px 0" } }, "暂未收到错题反馈。在「记忆」页提问后点 👎 标错，就会自动进入进化池。")
          : h(
              "div",
              { style: { display: "flex", flexDirection: "column", gap: "7px" } },
              ...onlineCases.slice(0, 15).map((c: any, idx: number) =>
                h(
                  "div",
                  {
                    key: c.id || idx,
                    style: {
                      padding: "8px 10px",
                      borderRadius: "9px",
                      background: "rgba(148,163,184,0.05)",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: "8px",
                    },
                  },
                  h("span", { style: { fontSize: "12.5px" } }, c.question || "(未记录问题)"),
                  h(
                    "span",
                    {
                      className: "sxj-badge",
                      style: {
                        background: c.rating === "up" ? "rgba(16,185,129,0.16)" : "rgba(244,63,94,0.16)",
                        color: c.rating === "up" ? "#10b981" : "#f43f5e",
                        flexShrink: 0,
                      },
                    },
                    c.rating === "up" ? "准确" : "待优化"
                  )
                )
              )
            )
        : h(
            "div",
            null,
            h(
              "div",
              { style: { display: "flex", gap: "5px", flexWrap: "wrap", marginBottom: "10px" } },
              h("button", { className: `sxj-chip ${activeCat === "ALL" ? "active" : ""}`, onClick: () => setActiveCat("ALL") }, "全部"),
              ...(bank.categories || []).slice(0, 7).map((cat: any, idx: number) =>
                h(
                  "button",
                  {
                    key: cat.name,
                    className: `sxj-chip ${activeCat === cat.name ? "active" : ""}`,
                    onClick: () => setActiveCat(cat.name),
                  },
                  h("span", { style: { width: "6px", height: "6px", borderRadius: "999px", background: THEME_COLORS[idx % THEME_COLORS.length] } }),
                  `${CATEGORY_ZH[cat.name] || cat.name} ${cat.count}`
                )
              )
            ),
            h(
              "div",
              { style: { display: "flex", flexDirection: "column", gap: "6px", maxHeight: "260px", overflowY: "auto" } },
              ...filteredBank.slice(0, 28).map((c: any, idx: number) =>
                h(
                  "div",
                  {
                    key: c.id || idx,
                    style: {
                      padding: "7px 10px",
                      borderRadius: "8px",
                      background: "rgba(148,163,184,0.05)",
                      display: "flex",
                      justifyContent: "space-between",
                      gap: "8px",
                      alignItems: "center",
                    },
                  },
                  h("span", { style: { fontSize: "12.5px" } }, c.question),
                  h("span", { className: "sxj-muted", style: { fontSize: "11px", flexShrink: 0 } }, CATEGORY_ZH[c.category] || c.category)
                )
              )
            )
          )
    )
  );
}
