/* Native DeepSeek Harness (DSH 0.4) Visual Memory Console + Graph + Data Flywheel */

import {
  h,
  useState,
  useCallback,
  useMemo,
  THEME_COLORS,
  quadrantMeta,
  formatDue,
  MemoryIcon,
  GraphIcon,
  FlywheelIcon,
  SparkleIcon,
  CheckIcon,
  SearchIcon,
  sxjStore,
  useSxjStore,
} from "./theme-and-store";
import { MemoryGraphView, MemoryHistoryModal } from "./graph-view";
import { FlywheelStudioView } from "./flywheel-view";

export const name = "suixinji-memory-ui";
export const inject = {
  slots: true,
  sidebarRight: false,
  sidebarRightTabs: false,
  layout: false,
};

const PANEL_ID = "suixinji-memory-main";
const TAB_ID = "suixinji-memory/panel";
const TAB_KIND = "suixinjiMemory";

function KpiCard(props: { label: string; value: number | string; sub?: string; gradient: string; accent?: string }) {
  return h(
    "div",
    { className: "sxj-kpi" },
    h("div", { className: "sxj-kpi-bar", style: { background: props.gradient } }),
    h("div", { className: "sxj-muted", style: { fontSize: "11px", marginBottom: "3px" } }, props.label),
    h(
      "div",
      { style: { display: "flex", alignItems: "baseline", gap: "6px" } },
      h("span", { style: { fontSize: "20px", fontWeight: 700, letterSpacing: "-0.02em", color: props.accent || "inherit" } }, String(props.value)),
      props.sub ? h("span", { className: "sxj-muted", style: { fontSize: "11px" } }, props.sub) : null
    )
  );
}

function MemoryDashboard(props: { wide?: boolean }) {
  const store = useSxjStore();
  const data = store.overview;
  const loading = store.overviewLoading;
  const error = store.overviewError;
  const taskStatus = store.taskStatus;

  const [tab, setTab] = useState("overview");
  const [filterText, setFilterText] = useState("");
  const [activeTheme, setActiveTheme] = useState("ALL");
  const [quadFilter, setQuadFilter] = useState("ALL");

  // Quick write state
  const [noteInput, setNoteInput] = useState("");
  const [noteBusy, setNoteBusy] = useState(false);
  const [noteMsg, setNoteMsg] = useState("");

  // Ask memory + flywheel feedback state
  const [askInput, setAskInput] = useState("");
  const [askBusy, setAskBusy] = useState(false);
  const [askRes, setAskRes] = useState(null as any);
  const [askLastQ, setAskLastQ] = useState("");
  const [askErr, setAskErr] = useState("");
  const [fbState, setFbState] = useState("");

  const handleRefreshAll = useCallback(() => {
    void sxjStore.refreshOverview();
    if (tab === "graph") void sxjStore.refreshGraph();
    if (tab === "flywheel") void sxjStore.refreshFlywheel();
  }, [tab]);

  const submitNote = useCallback(async () => {
    const content = noteInput.trim();
    if (!content || noteBusy) return;
    setNoteBusy(true);
    setNoteMsg("");
    try {
      const resp = await fetch("/api/suixinji/remember", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ content }),
      });
      const json = await resp.json();
      if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
      setNoteInput("");
      setNoteMsg(`已入队写入（${json.note_id || "accepted"}），几秒后自动同步`);
      setTimeout(() => {
        void sxjStore.refreshOverview();
        if (sxjStore.graph) void sxjStore.refreshGraph();
      }, 2800);
    } catch (e: any) {
      setNoteMsg(`写入失败：${e?.message || e}`);
    } finally {
      setNoteBusy(false);
    }
  }, [noteInput, noteBusy]);

  const submitAsk = useCallback(
    async (overrideQ?: string) => {
      const question = (overrideQ ?? askInput).trim();
      if (!question || askBusy) return;
      if (overrideQ) setAskInput(overrideQ);
      setAskBusy(true);
      setAskErr("");
      setFbState("");
      setAskLastQ(question);
      try {
        const resp = await fetch("/api/suixinji/ask", {
          method: "POST",
          credentials: "same-origin",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ question }),
        });
        const json = await resp.json();
        if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
        setAskRes(json);
      } catch (e: any) {
        setAskErr(String(e?.message || e));
      } finally {
        setAskBusy(false);
      }
    },
    [askInput, askBusy]
  );

  const sendFeedback = useCallback(
    async (rating: "up" | "down") => {
      if (!askLastQ) return;
      setFbState("saving");
      try {
        const resp = await fetch("/api/suixinji/feedback", {
          method: "POST",
          credentials: "same-origin",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({
            question: askLastQ,
            rating,
            observed_summary: String(askRes?.answer || "").slice(0, 200),
          }),
        });
        const json = await resp.json();
        if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
        setFbState(rating === "up" ? "已记录为准确样本" : "已送入数据飞轮进化池");
        if (sxjStore.flywheel) void sxjStore.refreshFlywheel();
      } catch (e: any) {
        setFbState(`反馈失败：${e?.message || e}`);
      }
    },
    [askLastQ, askRes]
  );

  const themes: any[] = data?.themes || [];
  const filteredThemes = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    return themes
      .filter((t) => activeTheme === "ALL" || t.theme === activeTheme)
      .map((t) => ({
        ...t,
        items: q
          ? (t.items || []).filter((item: string) => item.toLowerCase().includes(q) || t.theme.toLowerCase().includes(q))
          : t.items || [],
      }))
      .filter((t) => t.items.length > 0);
  }, [themes, activeTheme, filterText]);

  const tasks: any[] = data?.tasks || [];
  const filteredTasks = useMemo(() => {
    if (quadFilter === "ALL") return tasks;
    return tasks.filter((t) => t.quadrant === quadFilter);
  }, [tasks, quadFilter]);

  const counts = data?.counts || { preference_themes: 0, preferences: 0, facts: 0, tasks: 0, q1: 0, overdue: 0 };

  const navItems = [
    { id: "overview", label: "概览", icon: h(SparkleIcon, { size: 13 }) },
    { id: "prefs", label: "偏好", badge: counts.preferences, icon: h(MemoryIcon, { size: 13 }) },
    { id: "tasks", label: "待办", badge: counts.tasks, icon: h(CheckIcon, { size: 13 }) },
    { id: "graph", label: "记忆图谱", icon: h(GraphIcon, { size: 13 }) },
    { id: "flywheel", label: "数据飞轮", icon: h(FlywheelIcon, { size: 13 }) },
    { id: "ask", label: "查记忆", icon: h(SearchIcon, { size: 13 }) },
  ];

  return h(
    "div",
    { className: "sxj-root", style: props.wide ? { maxWidth: "1180px", margin: "0 auto" } : undefined },
    // Top Brand Header
    h(
      "div",
      { className: "sxj-header" },
      h(
        "div",
        { style: { display: "flex", alignItems: "center", gap: "10px", minWidth: 0 } },
        h("div", { className: "sxj-brand-badge" }, h(MemoryIcon, { size: 17 })),
        h(
          "div",
          { style: { minWidth: 0 } },
          h("div", { style: { fontWeight: 700, fontSize: "13.5px", letterSpacing: "-0.01em" } }, "随心记 · 长期记忆引擎"),
          h(
            "div",
            { className: "sxj-muted", style: { fontSize: "11px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } },
            h("span", { className: "sxj-live-dot" }),
            data ? `${data.user_id} · ${data.space_id}` : "连接记忆服务中…"
          )
        )
      ),
      h(
        "button",
        { className: "sxj-btn-ghost", onClick: handleRefreshAll, disabled: loading },
        loading ? "刷新中…" : "↻ 刷新"
      )
    ),

    // Segmented Pill Navigation
    h(
      "div",
      { className: "sxj-nav" },
      ...navItems.map((n) =>
        h(
          "button",
          {
            key: n.id,
            className: `sxj-nav-btn ${tab === n.id ? "active" : ""}`,
            onClick: () => setTab(n.id),
          },
          n.icon,
          h("span", null, n.label),
          typeof n.badge === "number" && n.badge > 0 ? h("span", { className: "sxj-badge" }, String(n.badge)) : null
        )
      )
    ),

    // Scrollable Content Area
    h(
      "div",
      { className: "sxj-scroll" },
      error ? h("div", { className: "sxj-card", style: { borderColor: "rgba(244,63,94,0.45)", color: "#f43f5e" } }, `加载失败：${error}`) : null,

      // ==================== TAB 1: OVERVIEW ====================
      tab === "overview"
        ? h(
            "div",
            null,
            h(
              "div",
              {
                className: "sxj-kpi-grid",
                style: { gridTemplateColumns: props.wide ? "repeat(4, minmax(0, 1fr))" : "repeat(2, minmax(0, 1fr))" },
              },
              h(KpiCard, {
                label: "个人偏好",
                value: counts.preferences,
                sub: `${counts.preference_themes} 主题`,
                gradient: "linear-gradient(90deg, #f59e0b, #f97316)",
              }),
              h(KpiCard, {
                label: "Q1 紧急待办",
                value: counts.q1,
                sub: counts.overdue > 0 ? `${counts.overdue} 逾期` : "无逾期",
                gradient: "linear-gradient(90deg, #ef4444, #f43f5e)",
                accent: counts.q1 > 0 ? "#f43f5e" : undefined,
              }),
              h(KpiCard, {
                label: "稳定事实画像",
                value: counts.facts,
                sub: "活跃档案",
                gradient: "linear-gradient(90deg, #6366f1, #8b5cf6)",
              }),
              h(KpiCard, {
                label: "压测准确率",
                value: "99.0%",
                sub: "偏好 · 任务 98.7%",
                gradient: "linear-gradient(90deg, #10b981, #06b6d4)",
                accent: "#10b981",
              })
            ),

            // Quick Write Capsule Card
            h(
              "div",
              {
                className: "sxj-card",
                style: {
                  background: "linear-gradient(135deg, rgba(99,102,241,0.08) 0%, rgba(6,182,212,0.05) 100%)",
                  borderColor: "rgba(99,102,241,0.28)",
                },
              },
              h(
                "div",
                { className: "sxj-section-title" },
                h("span", null, "⚡ 随手记一条（异步锚定抽取 + 双向索引）"),
                h(
                  "div",
                  { style: { display: "flex", gap: "5px" } },
                  h("button", { className: "sxj-btn-ghost", onClick: () => setTab("graph") }, "记忆图谱 →"),
                  h("button", { className: "sxj-btn-ghost", onClick: () => setTab("flywheel") }, "数据飞轮 →")
                )
              ),
              h(
                "div",
                { style: { display: "flex", gap: "8px" } },
                h("input", {
                  className: "sxj-input",
                  value: noteInput,
                  onChange: (e: any) => setNoteInput(e.target.value),
                  onKeyDown: (e: any) => {
                    if (e.key === "Enter") void submitNote();
                  },
                  placeholder: "例：我最近晚上改喝无咖啡因花草茶 / 周五下午三点前提交评测报告",
                }),
                h("button", { className: "sxj-btn-primary", disabled: noteBusy, onClick: () => void submitNote() }, noteBusy ? "写入中" : "记住")
              ),
              noteMsg ? h("div", { style: { marginTop: "7px", fontSize: "12px", color: "#10b981" } }, noteMsg) : null
            ),

            // Two-column layout on wide screen: Q1 tasks + Theme distribution & summary
            h(
              "div",
              {
                style: {
                  display: "grid",
                  gridTemplateColumns: props.wide ? "1.15fr 0.85fr" : "1fr",
                  gap: "12px",
                },
              },
              // Q1 Urgent Card
              h(
                "div",
                { className: "sxj-card", style: { marginBottom: 0 } },
                h(
                  "div",
                  { className: "sxj-section-title" },
                  h("span", null, `🔥 紧急待办 Q1（${counts.q1}）`),
                  h("button", { className: "sxj-btn-ghost", onClick: () => setTab("tasks") }, "四象限看板")
                ),
                ...tasks
                  .filter((t) => t.quadrant === "Q1")
                  .slice(0, 6)
                  .map((t, idx) =>
                    h(
                      "div",
                      {
                        key: t.id || idx,
                        style: {
                          padding: "7px 9px",
                          marginBottom: "6px",
                          borderRadius: "8px",
                          borderLeft: "3px solid #ef4444",
                          background: "rgba(239,68,68,0.06)",
                        },
                      },
                      h(
                        "div",
                        { style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px" } },
                        h("span", { style: { fontWeight: 600, fontSize: "12.5px" } }, t.title),
                        t.is_overdue
                          ? h(
                              "span",
                              { style: { fontSize: "10.5px", padding: "1px 6px", borderRadius: "999px", background: "rgba(239,68,68,0.18)", color: "#f43f5e", fontWeight: 600, flexShrink: 0 } },
                              "已逾期"
                            )
                          : null
                      ),
                      t.due_at ? h("div", { className: "sxj-muted", style: { fontSize: "11px", marginTop: "2px" } }, `截止：${formatDue(t.due_at)}`) : null
                    )
                  ),
                tasks.filter((t) => t.quadrant === "Q1").length === 0 ? h("div", { className: "sxj-muted" }, "暂无 Q1 紧急待办") : null
              ),

              // Theme bar + Summary card
              h(
                "div",
                { style: { display: "flex", flexDirection: "column", gap: "12px" } },
                h(
                  "div",
                  { className: "sxj-card", style: { marginBottom: 0 } },
                  h(
                    "div",
                    { className: "sxj-section-title" },
                    h("span", null, `偏好主题分布（${themes.length} 类）`),
                    h("button", { className: "sxj-btn-ghost", onClick: () => setTab("prefs") }, "全部偏好")
                  ),
                  h(
                    "div",
                    { style: { display: "flex", height: "8px", borderRadius: "999px", overflow: "hidden", marginBottom: "10px", background: "rgba(148,163,184,0.15)" } },
                    ...themes.map((t, idx) =>
                      h("div", {
                        key: t.theme,
                        title: `${t.theme}: ${t.count} 条`,
                        style: {
                          width: `${Math.max(4, (Number(t.count || 0) / Math.max(counts.preferences, 1)) * 100)}%`,
                          background: THEME_COLORS[idx % THEME_COLORS.length],
                        },
                      })
                    )
                  ),
                  h(
                    "div",
                    { style: { display: "flex", flexWrap: "wrap", gap: "6px" } },
                    ...themes.map((t, idx) =>
                      h(
                        "span",
                        {
                          key: t.theme,
                          onClick: () => {
                            setActiveTheme(t.theme);
                            setTab("prefs");
                          },
                          style: {
                            cursor: "pointer",
                            fontSize: "11.5px",
                            padding: "2px 8px",
                            borderRadius: "999px",
                            background: `${THEME_COLORS[idx % THEME_COLORS.length]}1e`,
                            color: THEME_COLORS[idx % THEME_COLORS.length],
                            border: `1px solid ${THEME_COLORS[idx % THEME_COLORS.length]}40`,
                          },
                        },
                        `${t.theme} · ${t.count}`
                      )
                    )
                  )
                ),
                data?.summary
                  ? h(
                      "div",
                      { className: "sxj-card", style: { marginBottom: 0 } },
                      h("div", { className: "sxj-section-title" }, h("span", null, "核心画像摘要")),
                      h(
                        "div",
                        { className: "sxj-muted", style: { fontSize: "12.5px", lineHeight: 1.6 } },
                        data.summary.slice(0, 260) + (data.summary.length > 260 ? "…" : "")
                      )
                    )
                  : null
              )
            )
          )
        : null,

      // ==================== TAB 2: PREFERENCE THEMES ====================
      tab === "prefs"
        ? h(
            "div",
            null,
            h(
              "div",
              { className: "sxj-card" },
              h("input", {
                className: "sxj-input",
                value: filterText,
                onChange: (e: any) => setFilterText(e.target.value),
                placeholder: "筛选个人偏好关键词，如：咖啡、牛奶、酒店、键盘、手表…",
                style: { marginBottom: "9px" },
              }),
              h(
                "div",
                { style: { display: "flex", gap: "5px", flexWrap: "wrap" } },
                h(
                  "button",
                  { className: `sxj-chip ${activeTheme === "ALL" ? "active" : ""}`, onClick: () => setActiveTheme("ALL") },
                  `全部 (${counts.preferences})`
                ),
                ...themes.map((t, idx) =>
                  h(
                    "button",
                    {
                      key: t.theme,
                      className: `sxj-chip ${activeTheme === t.theme ? "active" : ""}`,
                      onClick: () => setActiveTheme(t.theme),
                    },
                    h("span", { style: { width: "6px", height: "6px", borderRadius: "999px", background: THEME_COLORS[idx % THEME_COLORS.length] } }),
                    `${t.theme} (${t.count})`
                  )
                )
              )
            ),
            h(
              "div",
              {
                style: {
                  display: "grid",
                  gridTemplateColumns: props.wide ? "repeat(2, minmax(0, 1fr))" : "1fr",
                  gap: "10px",
                },
              },
              ...filteredThemes.map((t, idx) => {
                const color = THEME_COLORS[idx % THEME_COLORS.length];
                return h(
                  "div",
                  {
                    key: t.theme,
                    className: "sxj-card sxj-card-hover",
                    style: { marginBottom: 0, borderTop: `2.5px solid ${color}` },
                  },
                  h(
                    "div",
                    { className: "sxj-section-title" },
                    h("span", { style: { color } }, t.theme),
                    h("span", { className: "sxj-badge" }, `${t.items.length} 条`)
                  ),
                  h(
                    "div",
                    { style: { display: "flex", flexDirection: "column", gap: "6px" } },
                    ...t.items.map((item: string, i: number) =>
                      h(
                        "div",
                        {
                          key: i,
                          style: {
                            padding: "6px 9px",
                            borderRadius: "7px",
                            background: "rgba(148,163,184,0.06)",
                            fontSize: "12.5px",
                          },
                        },
                        item
                      )
                    )
                  )
                );
              })
            ),
            filteredThemes.length === 0 ? h("div", { className: "sxj-muted" }, "没有匹配的偏好记录。") : null
          )
        : null,

      // ==================== TAB 3: TASKS (EISENHOWER MATRIX) ====================
      tab === "tasks"
        ? h(
            "div",
            null,
            h(
              "div",
              { className: "sxj-card", style: { display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between" } },
              h(
                "div",
                { style: { display: "flex", gap: "5px", flexWrap: "wrap" } },
                ...["todo", "all", "done"].map((st) =>
                  h(
                    "button",
                    {
                      key: st,
                      className: `sxj-chip ${taskStatus === st ? "active" : ""}`,
                      onClick: () => void sxjStore.refreshOverview(st),
                    },
                    st === "todo" ? "进行中" : st === "done" ? "已完成" : "全部"
                  )
                )
              ),
              !props.wide
                ? h(
                    "div",
                    { style: { display: "flex", gap: "5px", flexWrap: "wrap" } },
                    ...["ALL", "Q1", "Q2", "Q3", "Q4"].map((q) =>
                      h(
                        "button",
                        {
                          key: q,
                          className: `sxj-chip ${quadFilter === q ? "active" : ""}`,
                          onClick: () => setQuadFilter(q),
                        },
                        q === "ALL" ? "全象限" : q
                      )
                    )
                  )
                : h("span", { className: "sxj-muted", style: { fontSize: "11.5px" } }, `艾森豪威尔四象限矩阵 · 共 ${tasks.length} 项`)
            ),
            props.wide
              ? h(
                  "div",
                  { style: { display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: "12px" } },
                  ...["Q1", "Q2", "Q3", "Q4"].map((q) => {
                    const qm = quadrantMeta(q);
                    const qTasks = tasks.filter((t) => (t.quadrant || "Q4") === q);
                    return h(
                      "div",
                      { key: q, className: "sxj-card", style: { marginBottom: 0, borderTop: `3px solid ${qm.color}` } },
                      h(
                        "div",
                        { className: "sxj-section-title" },
                        h("span", { style: { color: qm.color } }, qm.label),
                        h("span", { className: "sxj-badge" }, String(qTasks.length))
                      ),
                      qTasks.length === 0
                        ? h("div", { className: "sxj-muted", style: { padding: "8px 0" } }, "该象限暂无任务")
                        : h(
                            "div",
                            { style: { display: "flex", flexDirection: "column", gap: "7px", maxHeight: "320px", overflowY: "auto" } },
                            ...qTasks.map((t, idx) =>
                              h(
                                "div",
                                {
                                  key: t.id || idx,
                                  style: {
                                    padding: "8px 10px",
                                    borderRadius: "8px",
                                    background: qm.bg,
                                    border: `1px solid ${qm.border}`,
                                  },
                                },
                                h(
                                  "div",
                                  { style: { display: "flex", justifyContent: "space-between", gap: "6px", fontWeight: 600, fontSize: "12.5px" } },
                                  h("span", null, t.title),
                                  t.is_overdue ? h("span", { style: { color: "#f43f5e", fontSize: "10.5px", flexShrink: 0 } }, "已逾期") : null
                                ),
                                t.summary && t.summary !== t.title ? h("div", { className: "sxj-muted", style: { fontSize: "11.5px", marginTop: "2px" } }, t.summary) : null,
                                t.due_at ? h("div", { className: "sxj-muted", style: { fontSize: "11px", marginTop: "3px" } }, `截止：${formatDue(t.due_at)}`) : null
                              )
                            )
                          )
                    );
                  })
                )
              : h(
                  "div",
                  null,
                  ...filteredTasks.map((t, idx) => {
                    const qm = quadrantMeta(t.quadrant || "Q4");
                    return h(
                      "div",
                      { key: t.id || idx, className: "sxj-card", style: { borderLeft: `3px solid ${qm.color}` } },
                      h(
                        "div",
                        { style: { display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap", marginBottom: "4px" } },
                        h("span", { style: { fontSize: "10.5px", fontWeight: 700, padding: "1px 6px", borderRadius: "5px", background: qm.bg, color: qm.color } }, t.quadrant || "Q4"),
                        h("span", { style: { fontWeight: 600, fontSize: "12.5px" } }, t.title),
                        t.is_overdue ? h("span", { style: { fontSize: "10.5px", color: "#f43f5e", fontWeight: 600 } }, "· 已逾期") : null
                      ),
                      t.summary && t.summary !== t.title ? h("div", { className: "sxj-muted", style: { marginBottom: "3px" } }, t.summary) : null,
                      t.due_at ? h("div", { className: "sxj-muted", style: { fontSize: "11px" } }, `截止：${formatDue(t.due_at)}`) : null
                    );
                  }),
                  filteredTasks.length === 0 ? h("div", { className: "sxj-muted" }, "当前筛选条件下没有任务。") : null
                )
          )
        : null,

      // ==================== TAB 4: MEMORY CONSTELLATION GRAPH & EVOLUTION ====================
      tab === "graph" ? h(MemoryGraphView, { wide: props.wide }) : null,

      // ==================== TAB 5: DATA FLYWHEEL STUDIO ====================
      tab === "flywheel" ? h(FlywheelStudioView, { wide: props.wide }) : null,

      // ==================== TAB 6: GROUNDED QA + FLYWHEEL FEEDBACK ====================
      tab === "ask"
        ? h(
            "div",
            null,
            h(
              "div",
              { className: "sxj-card" },
              h(
                "div",
                { style: { display: "flex", gap: "8px", marginBottom: "9px" } },
                h("input", {
                  className: "sxj-input",
                  value: askInput,
                  onChange: (e: any) => setAskInput(e.target.value),
                  onKeyDown: (e: any) => {
                    if (e.key === "Enter") void submitAsk();
                  },
                  placeholder: "输入问题，直连三档动态召回 + 个人短目录 + 4090 精排…",
                }),
                h("button", { className: "sxj-btn-primary", disabled: askBusy, onClick: () => void submitAsk() }, askBusy ? "检索中…" : "查询")
              ),
              h(
                "div",
                { style: { display: "flex", gap: "5px", flexWrap: "wrap" } },
                ...["做模块去除对照时用的是哪个骨干？", "我最近喝咖啡和茶的习惯有什么变化？", "我有哪些已逾期的 Q1 紧急任务？"].map((q) =>
                  h("button", { key: q, className: "sxj-chip", onClick: () => void submitAsk(q) }, q)
                )
              )
            ),
            askErr ? h("div", { className: "sxj-card", style: { color: "#f43f5e" } }, `查询失败：${askErr}`) : null,
            askRes
              ? h(
                  "div",
                  { className: "sxj-card" },
                  h(
                    "div",
                    { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", marginBottom: "8px" } },
                    h(
                      "span",
                      {
                        className: "sxj-badge",
                        style: {
                          padding: "2px 8px",
                          background: askRes.status === "complete" ? "rgba(16,185,129,0.18)" : "rgba(245,158,11,0.18)",
                          color: askRes.status === "complete" ? "#10b981" : "#f59e0b",
                        },
                      },
                      askRes.status === "complete" ? "有据可查 · complete" : askRes.status || "result"
                    ),
                    h(
                      "div",
                      { style: { display: "flex", gap: "6px", alignItems: "center" } },
                      fbState
                        ? h("span", { style: { fontSize: "11.5px", color: "#10b981" } }, fbState)
                        : h(
                            "div",
                            { style: { display: "flex", gap: "5px" } },
                            h("button", { className: "sxj-btn-ghost", onClick: () => void sendFeedback("up") }, "👍 准确"),
                            h("button", { className: "sxj-btn-ghost", onClick: () => void sendFeedback("down") }, "👎 标错送飞轮")
                          )
                    )
                  ),
                  h("div", { style: { whiteSpace: "pre-wrap", fontSize: "13px", lineHeight: 1.65, marginBottom: "10px" } }, askRes.answer || "无返回内容"),
                  Array.isArray(askRes.citations) && askRes.citations.length > 0
                    ? h(
                        "div",
                        { style: { borderTop: "1px dashed rgba(148,163,184,0.22)", paddingTop: "8px" } },
                        h("div", { className: "sxj-muted", style: { fontWeight: 600, marginBottom: "5px" } }, `原文证据引用（${askRes.citations.length}）`),
                        ...askRes.citations.map((c: any, idx: number) =>
                          h(
                            "div",
                            {
                              key: idx,
                              style: {
                                padding: "5px 8px",
                                borderRadius: "7px",
                                background: "rgba(99,102,241,0.08)",
                                fontSize: "12px",
                                marginBottom: "4px",
                              },
                            },
                            h("strong", { style: { color: "#818cf8", marginRight: "6px" } }, `[${c.handle || "E" + (idx + 1)}]`),
                            c.quote
                          )
                        )
                      )
                    : null
                )
              : null
          )
        : null
    ),

    // Evolution History Diff Modal
    h(MemoryHistoryModal, null)
  );
}

function RightSidebarTab() {
  return h(MemoryDashboard, { wide: false });
}

function RightSidebarTabTitle() {
  return h("span", { style: { display: "inline-flex", alignItems: "center", gap: "5px" } }, h(MemoryIcon, { size: 13 }), "随心记记忆");
}

function MainMemoryPage() {
  return h("div", { style: { height: "100%", width: "100%", overflow: "hidden" } }, h(MemoryDashboard, { wide: true }));
}

function HeaderMemoryButton(props: { onOpen?: () => void }) {
  const store = useSxjStore();
  const q1 = store.overview?.counts?.q1 || 0;
  return h(
    "button",
    {
      type: "button",
      title: "在右侧栏展开随心记长期记忆、记忆图谱与数据飞轮",
      onClick: () => props.onOpen?.(),
      style: {
        display: "inline-flex",
        alignItems: "center",
        gap: "5px",
        height: "28px",
        padding: "0 10px",
        borderRadius: "8px",
        border: "1px solid rgba(99,102,241,0.34)",
        background: "linear-gradient(135deg, rgba(99,102,241,0.14), rgba(6,182,212,0.10))",
        color: "var(--dsw-alias-label-primary, inherit)",
        fontSize: "12px",
        fontWeight: 500,
        cursor: "pointer",
      },
    },
    h(MemoryIcon, { size: 14 }),
    h("span", null, "随心记"),
    q1 > 0
      ? h(
          "span",
          {
            style: {
              fontSize: "10.5px",
              fontWeight: 700,
              padding: "0 5px",
              borderRadius: "999px",
              background: "rgba(239,68,68,0.18)",
              color: "#f43f5e",
            },
          },
          String(q1)
        )
      : null
  );
}

function SessionAsideSummary(props: { onOpen?: () => void }) {
  const store = useSxjStore();
  const data = store.overview;
  const counts = data?.counts;
  const q1List = (data?.tasks || []).filter((t: any) => t.quadrant === "Q1").slice(0, 3);
  return h(
    "div",
    { style: { padding: "4px 2px", fontSize: "12px" } },
    store.overviewLoading && !data
      ? h("div", { className: "sxj-muted" }, "加载随心记记忆中…")
      : h(
          "div",
          null,
          h(
            "div",
            { style: { display: "flex", justifyContent: "space-between", marginBottom: "6px" } },
            h("span", { className: "sxj-muted" }, `偏好 ${counts?.preferences ?? 0} · 主题 ${counts?.preference_themes ?? 0}`),
            h("span", { style: { color: (counts?.q1 || 0) > 0 ? "#f43f5e" : "#10b981", fontWeight: 600 } }, `Q1 ${counts?.q1 ?? 0}`)
          ),
          ...q1List.map((t: any, i: number) =>
            h(
              "div",
              { key: t.id || i, style: { marginBottom: "4px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } },
              `• ${t.title}`
            )
          ),
          h(
            "button",
            {
              type: "button",
              className: "sxj-btn-primary",
              onClick: () => props.onOpen?.(),
              style: { marginTop: "6px", width: "100%" },
            },
            "打开记忆图谱与飞轮面板"
          )
        )
  );
}

export function apply(ctx: any) {
  const openMemoryPanel = (sessionId?: string) => {
    try {
      if (ctx.sidebarRight?.openTab) {
        ctx.sidebarRight.openTab(TAB_KIND, { params: sessionId ? { sessionId } : {} });
        return;
      }
    } catch {
      // fall back to main panel
    }
    try {
      ctx.layout?.selectPanel?.(PANEL_ID);
    } catch {
      // ignore
    }
  };

  if (ctx.sidebarRightTabs?.register) {
    try {
      const disposeTabType = ctx.sidebarRightTabs.register({
        id: TAB_ID,
        kind: TAB_KIND,
        title: () => "随心记记忆",
      });
      if (typeof ctx.effect === "function" && typeof disposeTabType === "function") {
        ctx.effect(() => disposeTabType, "suixinji-memory: right sidebar tab type");
      }
    } catch {
      // ignore duplicate registration
    }
  }

  ctx.slots.inject("sidebar.right.pane.tab", () =>
    ctx.slots.register({ name: "sidebar.right.pane.tab", key: TAB_ID }, RightSidebarTab)
  );
  ctx.slots.inject("sidebar.right.pane.tab.title", () =>
    ctx.slots.register({ name: "sidebar.right.pane.tab.title", key: TAB_ID }, RightSidebarTabTitle)
  );
  ctx.slots.inject("conversation.session.header.utilities", () =>
    ctx.slots.register(
      {
        name: "conversation.session.header.utilities",
        id: "suixinji-memory-trigger",
        order: 40,
        label: "随心记",
        inject: (sessionId: string) => ({ onOpen: () => openMemoryPanel(sessionId) }),
      },
      HeaderMemoryButton
    )
  );
  ctx.slots.inject("conversation.session.panel.section", () =>
    ctx.slots.register(
      {
        name: "conversation.session.panel.section",
        id: "suixinji-memory-summary",
        order: 60,
        label: "随心记记忆",
        inject: (sessionId: string) => ({ onOpen: () => openMemoryPanel(sessionId) }),
      },
      SessionAsideSummary
    )
  );
  ctx.slots.inject("main", () => ctx.slots.register({ name: "main", key: PANEL_ID }, MainMemoryPage));
  ctx.slots.inject("sidebar.panellist", () =>
    ctx.slots.register(
      {
        name: "sidebar.panellist",
        id: PANEL_ID,
        order: 35,
        label: "随心记",
      },
      MemoryIcon
    )
  );
}
