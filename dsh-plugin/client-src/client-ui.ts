/* Simplified, intuitive, visual-first DeepSeek Harness Memory Console (4 clean tabs) */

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
  CheckIcon,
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

function friendlyError(msg: string): string {
  if (/embedding unavailable|503/i.test(msg)) {
    return "4090 向量检索服务暂时未连通，请稍后重试或检查 18081 隧道状态。";
  }
  return msg;
}

function MemoryDashboard(props: { wide?: boolean }) {
  const store = useSxjStore();
  const data = store.overview;
  const loading = store.overviewLoading;
  const error = store.overviewError;
  const taskStatus = store.taskStatus;

  // 4 clean intuitive tabs: memory | tasks | graph | flywheel
  const [tab, setTab] = useState("memory");
  const [barMode, setBarMode] = useState("ask"); // "ask" | "remember"
  const [barInput, setBarInput] = useState("");
  const [barBusy, setBarBusy] = useState(false);
  const [barNoteMsg, setBarNoteMsg] = useState("");
  const [askRes, setAskRes] = useState(null as any);
  const [askLastQ, setAskLastQ] = useState("");
  const [askErr, setAskErr] = useState("");
  const [fbState, setFbState] = useState("");

  const [prefQuery, setPrefQuery] = useState("");
  const [activeTheme, setActiveTheme] = useState("ALL");
  const [quadFilter, setQuadFilter] = useState("ALL");
  const [busyTaskId, setBusyTaskId] = useState("");

  const handleRefresh = useCallback(() => {
    void sxjStore.refreshOverview();
    if (tab === "graph") void sxjStore.refreshGraph();
    if (tab === "flywheel") void sxjStore.refreshFlywheel();
  }, [tab]);

  const submitBar = useCallback(
    async (overrideText?: string, overrideMode?: "ask" | "remember") => {
      const mode = overrideMode || barMode;
      const text = (overrideText ?? barInput).trim();
      if (!text || barBusy) return;
      if (overrideMode) setBarMode(overrideMode);
      if (overrideText) setBarInput(overrideText);

      setBarBusy(true);
      setAskErr("");
      setBarNoteMsg("");
      setFbState("");

      try {
        if (mode === "remember") {
          const resp = await fetch("/api/suixinji/remember", {
            method: "POST",
            credentials: "same-origin",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ content: text }),
          });
          const json = await resp.json();
          if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
          setBarInput("");
          setBarNoteMsg("已记住，后台正在同步更新你的画像与待办。");
          setTimeout(() => void sxjStore.refreshOverview(), 2800);
        } else {
          setAskLastQ(text);
          const resp = await fetch("/api/suixinji/ask", {
            method: "POST",
            credentials: "same-origin",
            headers: { "content-type": "application/json" },
            body: JSON.stringify({ question: text }),
          });
          const json = await resp.json();
          if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
          setAskRes(json);
        }
      } catch (e: any) {
        const msg = friendlyError(String(e?.message || e));
        if (mode === "remember") setBarNoteMsg(`写入失败：${msg}`);
        else setAskErr(msg);
      } finally {
        setBarBusy(false);
      }
    },
    [barMode, barInput, barBusy]
  );

  const sendFeedback = useCallback(
    async (rating: "up" | "down") => {
      if (!askLastQ) return;
      setFbState("提交中…");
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
        setFbState(rating === "up" ? "已点赞" : "已送入飞轮进化池");
        if (sxjStore.flywheel) void sxjStore.refreshFlywheel();
      } catch (e: any) {
        setFbState(`反馈失败：${e?.message || e}`);
      }
    },
    [askLastQ, askRes]
  );

  const toggleTaskDone = useCallback(async (task: any) => {
    if (!task?.id || busyTaskId) return;
    setBusyTaskId(task.id);
    try {
      const action = task.task_status === "done" ? "reopen_task" : "complete_task";
      const resp = await fetch("/api/suixinji/tasks/batch", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ updates: [{ memory_id: task.id, action }] }),
      });
      const json = await resp.json();
      if (resp.ok && json.ok) {
        await sxjStore.refreshOverview();
      }
    } finally {
      setBusyTaskId("");
    }
  }, [busyTaskId]);

  const themes: any[] = data?.themes || [];
  const filteredThemes = useMemo(() => {
    const q = prefQuery.trim().toLowerCase();
    return themes
      .filter((t) => activeTheme === "ALL" || t.theme === activeTheme)
      .map((t) => ({
        ...t,
        items: q
          ? (t.items || []).filter((item: string) => item.toLowerCase().includes(q) || t.theme.toLowerCase().includes(q))
          : t.items || [],
      }))
      .filter((t) => t.items.length > 0);
  }, [themes, activeTheme, prefQuery]);

  const tasks: any[] = data?.tasks || [];
  const filteredTasks = useMemo(() => {
    if (quadFilter === "ALL") return tasks;
    return tasks.filter((t) => (t.quadrant || "Q4") === quadFilter);
  }, [tasks, quadFilter]);

  const counts = data?.counts || { preference_themes: 0, preferences: 0, facts: 0, tasks: 0, q1: 0, overdue: 0 };

  const navItems = [
    { id: "memory", label: "我的记忆", badge: counts.preferences, icon: h(MemoryIcon, { size: 13 }) },
    { id: "tasks", label: "待办", badge: counts.q1 > 0 ? counts.q1 : counts.tasks, icon: h(CheckIcon, { size: 13 }) },
    { id: "graph", label: "记忆图谱", icon: h(GraphIcon, { size: 13 }) },
    { id: "flywheel", label: "数据飞轮", icon: h(FlywheelIcon, { size: 13 }) },
  ];

  const renderTaskRow = (t: any, idx: number, accentColor: string) => {
    const isDone = t.task_status === "done";
    const isBusy = busyTaskId === t.id;
    return h(
      "div",
      {
        key: t.id || idx,
        style: {
          display: "flex",
          alignItems: "flex-start",
          gap: "9px",
          padding: "9px 11px",
          borderRadius: "10px",
          background: "rgba(148,163,184,0.05)",
          borderLeft: `3px solid ${isDone ? "#10b981" : accentColor}`,
          opacity: isDone ? 0.68 : 1,
        },
      },
      h(
        "button",
        {
          type: "button",
          title: isDone ? "重新打开任务" : "标记为已完成",
          disabled: isBusy,
          onClick: () => void toggleTaskDone(t),
          style: {
            marginTop: "2px",
            width: "17px",
            height: "17px",
            borderRadius: "999px",
            flexShrink: 0,
            border: `1.8px solid ${isDone ? "#10b981" : accentColor}`,
            background: isDone ? "#10b981" : "transparent",
            color: "#ffffff",
            fontSize: "10.5px",
            fontWeight: 700,
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            cursor: "pointer",
            padding: 0,
          },
        },
        isDone ? "✓" : ""
      ),
      h(
        "div",
        { style: { minWidth: 0, flex: 1 } },
        h(
          "div",
          { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "6px" } },
          h(
            "span",
            { style: { fontWeight: 600, fontSize: "12.5px", textDecoration: isDone ? "line-through" : "none" } },
            t.title
          ),
          t.is_overdue && !isDone
            ? h("span", { style: { fontSize: "10.5px", color: "#f43f5e", fontWeight: 600, flexShrink: 0 } }, "已逾期")
            : null
        ),
        t.summary && t.summary !== t.title
          ? h("div", { className: "sxj-muted", style: { fontSize: "11.5px", marginTop: "2px" } }, t.summary)
          : null,
        t.due_at
          ? h("div", { className: "sxj-muted", style: { fontSize: "11px", marginTop: "2px" } }, `截止 ${formatDue(t.due_at)}`)
          : null
      )
    );
  };

  return h(
    "div",
    { className: "sxj-root", style: props.wide ? { maxWidth: "1080px", margin: "0 auto" } : undefined },
    // Minimal Header
    h(
      "div",
      { className: "sxj-header" },
      h(
        "div",
        { style: { display: "flex", alignItems: "center", gap: "9px", minWidth: 0 } },
        h("div", { className: "sxj-brand-badge" }, h(MemoryIcon, { size: 16 })),
        h(
          "div",
          { style: { display: "flex", alignItems: "center", gap: "8px", minWidth: 0 } },
          h("span", { style: { fontWeight: 700, fontSize: "14px", letterSpacing: "-0.01em" } }, "随心记"),
          h(
            "span",
            {
              className: "sxj-muted",
              style: {
                fontSize: "11px",
                padding: "1px 7px",
                borderRadius: "999px",
                background: "rgba(16,185,129,0.12)",
                color: "#10b981",
              },
            },
            h("span", { className: "sxj-live-dot" }),
            "记忆在线"
          )
        )
      ),
      h(
        "button",
        { className: "sxj-btn-ghost", onClick: handleRefresh, disabled: loading },
        loading ? "同步中…" : "↻ 刷新"
      )
    ),

    // Clean 4-Tab Nav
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

    // Content Scroll Area
    h(
      "div",
      { className: "sxj-scroll" },
      error ? h("div", { className: "sxj-card", style: { color: "#f43f5e" } }, friendlyError(error)) : null,

      // ==================== TAB 1: 我的记忆 (Unified Clean Home) ====================
      tab === "memory"
        ? h(
            "div",
            null,
            // Dual-mode Ask / Remember Capsule
            h(
              "div",
              {
                className: "sxj-card",
                style: {
                  background: "linear-gradient(135deg, rgba(99,102,241,0.09) 0%, rgba(6,182,212,0.05) 100%)",
                  borderColor: "rgba(99,102,241,0.28)",
                },
              },
              h(
                "div",
                { style: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "8px" } },
                h(
                  "div",
                  { style: { display: "flex", gap: "5px" } },
                  h(
                    "button",
                    { className: `sxj-chip ${barMode === "ask" ? "active" : ""}`, onClick: () => setBarMode("ask") },
                    "问记忆"
                  ),
                  h(
                    "button",
                    { className: `sxj-chip ${barMode === "remember" ? "active" : ""}`, onClick: () => setBarMode("remember") },
                    "记一条"
                  )
                ),
                h(
                  "div",
                  { style: { display: "flex", gap: "10px", fontSize: "11.5px" } },
                  h("span", { className: "sxj-muted", style: { cursor: "pointer" }, onClick: () => setTab("tasks") }, `紧急待办 ${counts.q1}`),
                  h("span", { className: "sxj-muted", style: { cursor: "pointer" }, onClick: () => setTab("graph") }, `稳定事实 ${counts.facts}`)
                )
              ),
              h(
                "div",
                { style: { display: "flex", gap: "8px" } },
                h("input", {
                  className: "sxj-input",
                  value: barInput,
                  onChange: (e: any) => setBarInput(e.target.value),
                  onKeyDown: (e: any) => {
                    if (e.key === "Enter") void submitBar();
                  },
                  placeholder:
                    barMode === "ask"
                      ? "问任何记忆，如：我喜欢喝什么？/ 消融实验用什么骨干？"
                      : "随手记一条偏好、事实或待办，如：周五下午交报告",
                }),
                h(
                  "button",
                  { className: "sxj-btn-primary", disabled: barBusy, onClick: () => void submitBar() },
                  barBusy ? "处理中…" : barMode === "ask" ? "查询" : "记住"
                )
              ),
              barNoteMsg ? h("div", { style: { marginTop: "8px", fontSize: "12px", color: "#10b981" } }, barNoteMsg) : null,
              askErr ? h("div", { style: { marginTop: "8px", fontSize: "12px", color: "#f43f5e" } }, askErr) : null,
              askRes && barMode === "ask"
                ? h(
                    "div",
                    {
                      style: {
                        marginTop: "10px",
                        paddingTop: "10px",
                        borderTop: "1px dashed rgba(148,163,184,0.22)",
                      },
                    },
                    h("div", { style: { whiteSpace: "pre-wrap", fontSize: "13px", lineHeight: 1.6, marginBottom: "8px" } }, askRes.answer || "无返回内容"),
                    Array.isArray(askRes.citations) && askRes.citations.length > 0
                      ? h(
                          "div",
                          { style: { display: "flex", flexDirection: "column", gap: "4px", marginBottom: "8px" } },
                          ...askRes.citations.slice(0, 4).map((c: any, idx: number) =>
                            h(
                              "div",
                              { key: idx, className: "sxj-muted", style: { fontSize: "11.5px" } },
                              h("strong", { style: { color: "#818cf8", marginRight: "5px" } }, `[${c.handle || "E" + (idx + 1)}]`),
                              c.quote
                            )
                          )
                        )
                      : null,
                    h(
                      "div",
                      { style: { display: "flex", alignItems: "center", justifyContent: "space-between" } },
                      h("span", { className: "sxj-muted", style: { fontSize: "11px" } }, askRes.status === "complete" ? "✓ 已核验原文证据" : askRes.status),
                      fbState
                        ? h("span", { style: { fontSize: "11.5px", color: "#10b981" } }, fbState)
                        : h(
                            "div",
                            { style: { display: "flex", gap: "5px" } },
                            h("button", { className: "sxj-btn-ghost", onClick: () => void sendFeedback("up") }, "👍 准确"),
                            h("button", { className: "sxj-btn-ghost", onClick: () => void sendFeedback("down") }, "👎 标错送飞轮")
                          )
                    )
                  )
                : null
            ),

            // Clean Preference Theme Filter + Cards
            h(
              "div",
              { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", marginBottom: "8px", flexWrap: "wrap" } },
              h(
                "div",
                { style: { display: "flex", gap: "5px", flexWrap: "wrap" } },
                h(
                  "button",
                  { className: `sxj-chip ${activeTheme === "ALL" ? "active" : ""}`, onClick: () => setActiveTheme("ALL") },
                  `全部偏好 (${counts.preferences})`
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
                    `${t.theme} ${t.count}`
                  )
                )
              ),
              h("input", {
                className: "sxj-input",
                value: prefQuery,
                onChange: (e: any) => setPrefQuery(e.target.value),
                placeholder: "筛选偏好…",
                style: { width: props.wide ? "200px" : "100%", padding: "5px 10px" },
              })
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
                  { key: t.theme, className: "sxj-card", style: { marginBottom: 0 } },
                  h(
                    "div",
                    { style: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "8px" } },
                    h(
                      "span",
                      { style: { fontWeight: 600, fontSize: "13px", display: "inline-flex", alignItems: "center", gap: "6px" } },
                      h("span", { style: { width: "8px", height: "8px", borderRadius: "999px", background: color } }),
                      t.theme
                    ),
                    h("span", { className: "sxj-muted", style: { fontSize: "11px" } }, `${t.items.length} 条`)
                  ),
                  h(
                    "div",
                    { style: { display: "flex", flexDirection: "column", gap: "5px" } },
                    ...t.items.map((item: string, i: number) =>
                      h("div", { key: i, style: { fontSize: "12.5px", paddingLeft: "14px", position: "relative" } },
                        h("span", { style: { position: "absolute", left: "3px", color } }, "·"),
                        item
                      )
                    )
                  )
                );
              })
            )
          )
        : null,

      // ==================== TAB 2: 待办 (Interactive Checkboxes + Matrix) ====================
      tab === "tasks"
        ? h(
            "div",
            null,
            h(
              "div",
              { style: { display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", marginBottom: "10px" } },
              h(
                "div",
                { style: { display: "flex", gap: "5px" } },
                ...["todo", "done", "all"].map((st) =>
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
                    { style: { display: "flex", gap: "4px" } },
                    ...["ALL", "Q1", "Q2", "Q3", "Q4"].map((q) =>
                      h("button", { key: q, className: `sxj-chip ${quadFilter === q ? "active" : ""}`, onClick: () => setQuadFilter(q) }, q === "ALL" ? "全部" : q)
                    )
                  )
                : h("span", { className: "sxj-muted", style: { fontSize: "11.5px" } }, "点击左侧圆圈可直接完成或重开任务")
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
                      { key: q, className: "sxj-card", style: { marginBottom: 0 } },
                      h(
                        "div",
                        { className: "sxj-section-title" },
                        h("span", { style: { color: qm.color } }, qm.label),
                        h("span", { className: "sxj-muted", style: { fontSize: "11.5px" } }, `${qTasks.length} 项`)
                      ),
                      qTasks.length === 0
                        ? h("div", { className: "sxj-muted", style: { padding: "6px 0" } }, "暂无任务")
                        : h(
                            "div",
                            { style: { display: "flex", flexDirection: "column", gap: "7px", maxHeight: "340px", overflowY: "auto" } },
                            ...qTasks.map((t, idx) => renderTaskRow(t, idx, qm.color))
                          )
                    );
                  })
                )
              : h(
                  "div",
                  { style: { display: "flex", flexDirection: "column", gap: "7px" } },
                  ...filteredTasks.map((t, idx) => renderTaskRow(t, idx, quadrantMeta(t.quadrant || "Q4").color)),
                  filteredTasks.length === 0 ? h("div", { className: "sxj-muted" }, "暂无匹配任务") : null
                )
          )
        : null,

      // ==================== TAB 3: 记忆图谱 ====================
      tab === "graph" ? h(MemoryGraphView, { wide: props.wide }) : null,

      // ==================== TAB 4: 数据飞轮 ====================
      tab === "flywheel" ? h(FlywheelStudioView, { wide: props.wide }) : null
    ),

    h(MemoryHistoryModal, null)
  );
}

function RightSidebarTab() {
  return h(MemoryDashboard, { wide: false });
}

function RightSidebarTabTitle() {
  return h("span", { style: { display: "inline-flex", alignItems: "center", gap: "5px" } }, h(MemoryIcon, { size: 13 }), "随心记");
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
      title: "打开随心记侧边栏（记忆 / 待办 / 图谱 / 飞轮）",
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
      ? h("div", { className: "sxj-muted" }, "加载中…")
      : h(
          "div",
          null,
          h(
            "div",
            { style: { display: "flex", justifyContent: "space-between", marginBottom: "6px" } },
            h("span", { className: "sxj-muted" }, `偏好 ${counts?.preferences ?? 0}`),
            h("span", { style: { color: (counts?.q1 || 0) > 0 ? "#f43f5e" : "#10b981", fontWeight: 600 } }, `紧急待办 ${counts?.q1 ?? 0}`)
          ),
          ...q1List.map((t: any, i: number) =>
            h("div", { key: t.id || i, style: { marginBottom: "3px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } }, `• ${t.title}`)
          ),
          h(
            "button",
            { type: "button", className: "sxj-btn-primary", onClick: () => props.onOpen?.(), style: { marginTop: "6px", width: "100%" } },
            "打开随心记面板"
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
      // fallback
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
        title: () => "随心记",
      });
      if (typeof ctx.effect === "function" && typeof disposeTabType === "function") {
        ctx.effect(() => disposeTabType, "suixinji-memory: right sidebar tab type");
      }
    } catch {
      // ignore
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
        label: "随心记",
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
