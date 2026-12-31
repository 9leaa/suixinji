/* Native DeepSeek Harness (DSH 0.4) Client UI for Suixinji Long-Term Memory */

declare const require: (id: string) => any;
const React = require("react");
const { useState, useEffect, useCallback, useMemo } = React;
const h = React.createElement;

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

interface OverviewData {
  ok: boolean;
  user_id: string;
  space_id: string;
  endpoint: string;
  subject: string;
  summary: string;
  themes: Array<{ theme: string; count: number; is_dynamic?: boolean; items: string[] }>;
  preferences: string[];
  fact_cards: Array<{ title: string; summary: string; version: number }>;
  conflicts: string[];
  tasks: Array<{
    id: string;
    title: string;
    summary: string;
    quadrant: string;
    quadrant_label: string;
    task_status: string;
    due_at: string;
    is_overdue: boolean;
    blockers: string[];
  }>;
  counts: {
    preference_themes: number;
    preferences: number;
    facts: number;
    tasks: number;
    q1: number;
    overdue: number;
  };
  updated_at: string;
  error?: string;
}

// Shared reactive cache so Header badge, Rightbar tab, Session section, and Main panel stay in sync.
const store = {
  data: null as OverviewData | null,
  loading: false,
  error: "",
  taskStatus: "todo",
  listeners: new Set<() => void>(),
  notify() {
    for (const fn of store.listeners) {
      try {
        fn();
      } catch {
        // ignore listener errors
      }
    }
  },
  async refresh(taskStatus?: string) {
    if (taskStatus) store.taskStatus = taskStatus;
    store.loading = true;
    store.error = "";
    store.notify();
    try {
      const qs = new URLSearchParams({ subject: "user", task_status: store.taskStatus });
      const resp = await fetch(`/api/suixinji/overview?${qs.toString()}`, {
        credentials: "same-origin",
      });
      const json = (await resp.json()) as OverviewData;
      if (!resp.ok || !json.ok) {
        throw new Error(json.error || `HTTP ${resp.status}`);
      }
      store.data = json;
      store.error = "";
    } catch (err: any) {
      store.error = String(err?.message || err || "加载失败");
    } finally {
      store.loading = false;
      store.notify();
    }
  },
};

function useOverview() {
  const [, setTick] = useState(0);
  useEffect(() => {
    const onChange = () => setTick((n: number) => n + 1);
    store.listeners.add(onChange);
    if (!store.data && !store.loading) {
      void store.refresh();
    }
    return () => {
      store.listeners.delete(onChange);
    };
  }, []);
  return {
    data: store.data,
    loading: store.loading,
    error: store.error,
    taskStatus: store.taskStatus,
    refresh: store.refresh,
  };
}

function MemoryIcon(props: { size?: number }) {
  const size = props?.size || 16;
  return h(
    "svg",
    {
      width: size,
      height: size,
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      strokeWidth: 1.8,
      strokeLinecap: "round",
      strokeLinejoin: "round",
      style: { flexShrink: 0, display: "block" },
    },
    h("path", { d: "M12 3a6 6 0 0 0-6 6c0 2.2 1.2 4.1 3 5.2V17a1 1 0 0 0 1 1h4a1 1 0 0 0 1-1v-2.8c1.8-1.1 3-3 3-5.2a6 6 0 0 0-6-6Z" }),
    h("path", { d: "M9.5 21h5" }),
    h("path", { d: "M10 14h4" })
  );
}

const S = {
  root: {
    display: "flex",
    flexDirection: "column",
    width: "100%",
    height: "100%",
    minWidth: 0,
    minHeight: 0,
    boxSizing: "border-box",
    overflowX: "hidden",
    background: "var(--dsw-alias-bg-base, #ffffff)",
    color: "var(--dsw-alias-label-primary, #1f2329)",
    fontFamily: "var(--dsh-font-family-text, system-ui, -apple-system, sans-serif)",
    fontSize: "13px",
    lineHeight: 1.5,
  },
  header: {
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    gap: "8px",
    padding: "12px 14px 10px",
    borderBottom: "1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.18))",
  },
  tabsBar: {
    display: "flex",
    gap: "4px",
    padding: "8px 12px",
    borderBottom: "1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.15))",
    background: "var(--dsw-alias-bg-layer-1, rgba(128,128,128,0.04))",
  },
  scroll: {
    flex: 1,
    overflowY: "auto",
    padding: "12px 14px 20px",
  },
  card: {
    background: "var(--dsw-alias-bg-layer-1, rgba(128,128,128,0.06))",
    border: "1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.16))",
    borderRadius: "10px",
    padding: "10px 12px",
    marginBottom: "10px",
  },
  input: {
    width: "100%",
    boxSizing: "border-box",
    padding: "7px 10px",
    borderRadius: "8px",
    border: "1px solid var(--dsw-alias-border-l2, rgba(128,128,128,0.28))",
    background: "var(--dsw-alias-bg-base, transparent)",
    color: "var(--dsw-alias-label-primary, inherit)",
    fontSize: "12.5px",
    outline: "none",
  },
  btnPrimary: {
    padding: "6px 12px",
    borderRadius: "8px",
    border: "none",
    background: "var(--dsw-static-blue-500, #3b82f6)",
    color: "#ffffff",
    fontSize: "12px",
    fontWeight: 600,
    cursor: "pointer",
    whiteSpace: "nowrap",
    flexShrink: 0,
  },
  btnGhost: {
    padding: "4px 9px",
    borderRadius: "7px",
    border: "1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.24))",
    background: "transparent",
    color: "var(--dsw-alias-label-secondary, inherit)",
    fontSize: "12px",
    cursor: "pointer",
    whiteSpace: "nowrap",
  },
  muted: {
    color: "var(--dsw-alias-label-secondary, #6b7280)",
    fontSize: "12px",
  },
};

function quadrantColor(q: string) {
  if (q === "Q1") return { bg: "rgba(239,68,68,0.14)", fg: "var(--dsw-alias-state-error-primary, #dc2626)" };
  if (q === "Q2") return { bg: "rgba(59,130,246,0.14)", fg: "var(--dsw-alias-brand-primary, #2563eb)" };
  if (q === "Q3") return { bg: "rgba(245,158,11,0.16)", fg: "var(--dsw-alias-state-warn-primary, #d97706)" };
  return { bg: "rgba(107,114,128,0.14)", fg: "var(--dsw-alias-label-secondary, #6b7280)" };
}

function formatDue(due: string) {
  if (!due) return "";
  return due.replace("T", " ").replace("+08:00", "").slice(0, 16);
}

function StatPill(props: { label: string; value: number | string; accent?: string }) {
  return h(
    "div",
    {
      style: {
        flex: "1 1 70px",
        background: "var(--dsw-alias-bg-layer-1, rgba(128,128,128,0.06))",
        border: "1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.15))",
        borderRadius: "9px",
        padding: "8px 10px",
        textAlign: "center",
      },
    },
    h("div", { style: { fontSize: "17px", fontWeight: 600, color: props.accent || "inherit" } }, String(props.value)),
    h("div", { style: { fontSize: "11px", color: "var(--dsw-alias-label-secondary, #6b7280)", marginTop: "2px" } }, props.label)
  );
}

function MemoryDashboard(props: { wide?: boolean }) {
  const { data, loading, error, taskStatus, refresh } = useOverview();
  const [tab, setTab] = useState("overview");
  const [filterText, setFilterText] = useState("");
  const [quadFilter, setQuadFilter] = useState("ALL");
  const [collapsedThemes, setCollapsedThemes] = useState({} as Record<string, boolean>);

  // Quick write state
  const [noteInput, setNoteInput] = useState("");
  const [noteBusy, setNoteBusy] = useState(false);
  const [noteMsg, setNoteMsg] = useState("");

  // Ask memory state
  const [askInput, setAskInput] = useState("");
  const [askBusy, setAskBusy] = useState(false);
  const [askRes, setAskRes] = useState(null as any);
  const [askErr, setAskErr] = useState("");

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
      setNoteMsg(`已入队写入（${json.note_id || "accepted"}），几秒后自动更新画像`);
      setTimeout(() => void refresh(), 2800);
    } catch (e: any) {
      setNoteMsg(`写入失败：${e?.message || e}`);
    } finally {
      setNoteBusy(false);
    }
  }, [noteInput, noteBusy, refresh]);

  const submitAsk = useCallback(async () => {
    const question = askInput.trim();
    if (!question || askBusy) return;
    setAskBusy(true);
    setAskErr("");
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
  }, [askInput, askBusy]);

  const filteredThemes = useMemo(() => {
    const list = data?.themes || [];
    const q = filterText.trim().toLowerCase();
    if (!q) return list;
    return list
      .map((t) => ({
        ...t,
        items: (t.items || []).filter(
          (item) => item.toLowerCase().includes(q) || t.theme.toLowerCase().includes(q)
        ),
      }))
      .filter((t) => t.items.length > 0);
  }, [data, filterText]);

  const filteredTasks = useMemo(() => {
    const list = data?.tasks || [];
    if (quadFilter === "ALL") return list;
    return list.filter((t) => t.quadrant === quadFilter);
  }, [data, quadFilter]);

  const counts = data?.counts || { preference_themes: 0, preferences: 0, facts: 0, tasks: 0, q1: 0, overdue: 0 };

  const tabButton = (id: string, label: string) =>
    h(
      "button",
      {
        key: id,
        onClick: () => setTab(id),
        style: {
          flex: 1,
          padding: "5px 8px",
          borderRadius: "7px",
          border: "none",
          cursor: "pointer",
          fontSize: "12px",
          fontWeight: tab === id ? 600 : 400,
          background: tab === id ? "var(--dsw-alias-appearance-selected-fill, rgba(59,130,246,0.16))" : "transparent",
          color: tab === id ? "var(--dsw-alias-label-primary, #1f2329)" : "var(--dsw-alias-label-secondary, #6b7280)",
        },
      },
      label
    );

  return h(
    "div",
    { style: { ...S.root, maxWidth: props.wide ? "1040px" : "100%", margin: props.wide ? "0 auto" : undefined } },
    // Header
    h(
      "div",
      { style: S.header },
      h(
        "div",
        { style: { display: "flex", alignItems: "center", gap: "8px", minWidth: 0 } },
        h(MemoryIcon, { size: 17 }),
        h(
          "div",
          { style: { minWidth: 0 } },
          h("div", { style: { fontWeight: 600, fontSize: "13.5px" } }, "随心记 · 长期记忆"),
          h(
            "div",
            { style: { ...S.muted, fontSize: "11px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } },
            data ? `${data.user_id} · ${data.space_id}` : "连接本地记忆引擎中…"
          )
        )
      ),
      h(
        "button",
        { onClick: () => void refresh(), disabled: loading, style: S.btnGhost },
        loading ? "刷新中…" : "↻ 刷新"
      )
    ),
    // Tabs
    h(
      "div",
      { style: S.tabsBar },
      tabButton("overview", "概览"),
      tabButton("prefs", `偏好 (${counts.preferences})`),
      tabButton("tasks", `待办 (${counts.tasks})`),
      tabButton("ask", "查记忆")
    ),
    // Body
    h(
      "div",
      { style: S.scroll },
      error
        ? h(
            "div",
            { style: { ...S.card, borderColor: "var(--dsw-alias-state-error-primary, #dc2626)", color: "var(--dsw-alias-state-error-primary, #dc2626)" } },
            `加载记忆失败：${error}`
          )
        : null,

      // TAB 1: OVERVIEW
      tab === "overview"
        ? h(
            "div",
            null,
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
              h(StatPill, { label: "偏好主题", value: counts.preference_themes }),
              h(StatPill, { label: "个人偏好", value: counts.preferences }),
              h(StatPill, {
                label: "Q1 紧急待办",
                value: counts.q1,
                accent: counts.q1 > 0 ? "var(--dsw-alias-state-error-primary, #dc2626)" : undefined,
              }),
              h(StatPill, { label: "稳定事实", value: counts.facts })
            ),
            // Quick write card
            h(
              "div",
              { style: S.card },
              h("div", { style: { fontWeight: 600, marginBottom: "6px", fontSize: "12.5px" } }, "随手记一条（异步写入）"),
              h(
                "div",
                { style: { display: "flex", gap: "6px" } },
                h("input", {
                  value: noteInput,
                  onChange: (e: any) => setNoteInput(e.target.value),
                  onKeyDown: (e: any) => {
                    if (e.key === "Enter") void submitNote();
                  },
                  placeholder: "例：我最近不喝含糖饮料了 / 周五前交报告",
                  style: S.input,
                }),
                h("button", { onClick: () => void submitNote(), disabled: noteBusy, style: S.btnPrimary }, noteBusy ? "写入中" : "记住")
              ),
              noteMsg ? h("div", { style: { ...S.muted, marginTop: "6px" } }, noteMsg) : null
            ),
            // Q1 urgent preview
            h(
              "div",
              { style: S.card },
              h(
                "div",
                { style: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "8px" } },
                h("span", { style: { fontWeight: 600, fontSize: "12.5px" } }, `紧急待办 Q1（${counts.q1}）`),
                h("button", { onClick: () => setTab("tasks"), style: S.btnGhost }, "查看全部")
              ),
              ...(data?.tasks || [])
                .filter((t) => t.quadrant === "Q1")
                .slice(0, 5)
                .map((t, idx) =>
                  h(
                    "div",
                    {
                      key: t.id || idx,
                      style: {
                        padding: "6px 0",
                        borderTop: idx > 0 ? "1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.12))" : "none",
                      },
                    },
                    h(
                      "div",
                      { style: { fontWeight: 500, fontSize: "12.5px" } },
                      t.title,
                      t.is_overdue
                        ? h(
                            "span",
                            {
                              style: {
                                marginLeft: "6px",
                                fontSize: "10.5px",
                                padding: "1px 5px",
                                borderRadius: "4px",
                                background: "rgba(239,68,68,0.14)",
                                color: "var(--dsw-alias-state-error-primary, #dc2626)",
                              },
                            },
                            "已逾期"
                          )
                        : null
                    ),
                    t.due_at ? h("div", { style: { ...S.muted, fontSize: "11px" } }, `截止：${formatDue(t.due_at)}`) : null
                  )
                ),
              (data?.tasks || []).filter((t) => t.quadrant === "Q1").length === 0
                ? h("div", { style: S.muted }, "暂无 Q1 紧急待办")
                : null
            ),
            // Profile summary card
            data?.summary
              ? h(
                  "div",
                  { style: S.card },
                  h(
                    "div",
                    { style: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "6px" } },
                    h("span", { style: { fontWeight: 600, fontSize: "12.5px" } }, "核心画像摘要"),
                    h("button", { onClick: () => setTab("prefs"), style: S.btnGhost }, "按主题看偏好")
                  ),
                  h("div", { style: { fontSize: "12.5px", color: "var(--dsw-alias-label-secondary, #4b5563)" } }, data.summary.slice(0, 320) + (data.summary.length > 320 ? "…" : ""))
                )
              : null
          )
        : null,

      // TAB 2: PREFERENCE THEMES
      tab === "prefs"
        ? h(
            "div",
            null,
            h("input", {
              value: filterText,
              onChange: (e: any) => setFilterText(e.target.value),
              placeholder: "筛选偏好关键词，如：咖啡、牛奶、酒店、键盘…",
              style: { ...S.input, marginBottom: "10px" },
            }),
            ...filteredThemes.map((t) => {
              const collapsed = Boolean(collapsedThemes[t.theme]);
              return h(
                "div",
                { key: t.theme, style: S.card },
                h(
                  "div",
                  {
                    onClick: () =>
                      setCollapsedThemes((prev: Record<string, boolean>) => ({
                        ...prev,
                        [t.theme]: !prev[t.theme],
                      })),
                    style: {
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      cursor: "pointer",
                      fontWeight: 600,
                      fontSize: "12.5px",
                    },
                  },
                  h("span", null, `${collapsed ? "▸" : "▾"} ${t.theme}`),
                  h("span", { style: S.muted }, `${t.items.length} 条`)
                ),
                !collapsed
                  ? h(
                      "ul",
                      { style: { margin: "8px 0 0", paddingLeft: "16px" } },
                      ...t.items.map((item, i) =>
                        h("li", { key: i, style: { marginBottom: "4px", fontSize: "12.5px" } }, item)
                      )
                    )
                  : null
              );
            }),
            filteredThemes.length === 0 ? h("div", { style: S.muted }, "没有匹配的偏好记录。") : null
          )
        : null,

      // TAB 3: TASKS (Q1-Q4)
      tab === "tasks"
        ? h(
            "div",
            null,
            h(
              "div",
              { style: { display: "flex", gap: "6px", flexWrap: "wrap", marginBottom: "10px", alignItems: "center" } },
              ...["todo", "all", "done"].map((st) =>
                h(
                  "button",
                  {
                    key: st,
                    onClick: () => void refresh(st),
                    style: {
                      ...S.btnGhost,
                      background: taskStatus === st ? "var(--dsw-alias-appearance-selected-fill, rgba(59,130,246,0.14))" : "transparent",
                      color: taskStatus === st ? "var(--dsw-alias-brand-primary, #2563eb)" : undefined,
                    },
                  },
                  st === "todo" ? "进行中" : st === "done" ? "已完成" : "全部"
                )
              ),
              h("span", { style: { width: "1px", height: "14px", background: "var(--dsw-alias-border-l1, rgba(128,128,128,0.25))" } }),
              ...["ALL", "Q1", "Q2", "Q3", "Q4"].map((q) =>
                h(
                  "button",
                  {
                    key: q,
                    onClick: () => setQuadFilter(q),
                    style: {
                      ...S.btnGhost,
                      background: quadFilter === q ? "var(--dsw-alias-appearance-selected-fill, rgba(59,130,246,0.14))" : "transparent",
                      color: quadFilter === q ? "var(--dsw-alias-brand-primary, #2563eb)" : undefined,
                    },
                  },
                  q === "ALL" ? "全象限" : q
                )
              )
            ),
            ...filteredTasks.map((t, idx) => {
              const qc = quadrantColor(t.quadrant);
              return h(
                "div",
                { key: t.id || idx, style: S.card },
                h(
                  "div",
                  { style: { display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap", marginBottom: "4px" } },
                  t.quadrant
                    ? h(
                        "span",
                        {
                          style: {
                            fontSize: "11px",
                            fontWeight: 600,
                            padding: "1px 6px",
                            borderRadius: "5px",
                            background: qc.bg,
                            color: qc.fg,
                          },
                        },
                        t.quadrant
                      )
                    : null,
                  h("span", { style: { fontWeight: 600, fontSize: "12.5px" } }, t.title),
                  t.is_overdue
                    ? h(
                        "span",
                        { style: { fontSize: "11px", color: "var(--dsw-alias-state-error-primary, #dc2626)" } },
                        "· 已逾期"
                      )
                    : null
                ),
                t.summary && t.summary !== t.title ? h("div", { style: { ...S.muted, marginBottom: "4px" } }, t.summary) : null,
                t.due_at ? h("div", { style: { ...S.muted, fontSize: "11px" } }, `截止：${formatDue(t.due_at)}`) : null
              );
            }),
            filteredTasks.length === 0 ? h("div", { style: S.muted }, "当前筛选条件下没有任务。") : null
          )
        : null,

      // TAB 4: ASK MEMORY (GROUNDED QA)
      tab === "ask"
        ? h(
            "div",
            null,
            h(
              "div",
              { style: { display: "flex", gap: "6px", marginBottom: "10px" } },
              h("input", {
                value: askInput,
                onChange: (e: any) => setAskInput(e.target.value),
                onKeyDown: (e: any) => {
                  if (e.key === "Enter") void submitAsk();
                },
                placeholder: "问任何记忆，如：做模块去除对照时用的是哪个骨干？",
                style: S.input,
              }),
              h("button", { onClick: () => void submitAsk(), disabled: askBusy, style: S.btnPrimary }, askBusy ? "检索中…" : "查询")
            ),
            askErr
              ? h("div", { style: { ...S.card, color: "var(--dsw-alias-state-error-primary, #dc2626)" } }, `查询失败：${askErr}`)
              : null,
            askRes
              ? h(
                  "div",
                  { style: S.card },
                  h(
                    "div",
                    { style: { marginBottom: "6px", display: "flex", alignItems: "center", gap: "6px" } },
                    h(
                      "span",
                      {
                        style: {
                          fontSize: "11px",
                          fontWeight: 600,
                          padding: "2px 7px",
                          borderRadius: "5px",
                          background:
                            askRes.status === "complete"
                              ? "rgba(34,197,94,0.14)"
                              : askRes.status === "partial"
                                ? "rgba(245,158,11,0.16)"
                                : "rgba(107,114,128,0.16)",
                          color:
                            askRes.status === "complete"
                              ? "var(--dsw-alias-state-success-primary, #16a34a)"
                              : askRes.status === "partial"
                                ? "var(--dsw-alias-state-warn-primary, #d97706)"
                                : "var(--dsw-alias-label-secondary, #6b7280)",
                        },
                      },
                      askRes.status || "result"
                    )
                  ),
                  h("div", { style: { whiteSpace: "pre-wrap", fontSize: "13px", marginBottom: "8px" } }, askRes.answer || "无返回内容"),
                  Array.isArray(askRes.citations) && askRes.citations.length > 0
                    ? h(
                        "div",
                        { style: { borderTop: "1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.15))", paddingTop: "8px" } },
                        h("div", { style: { ...S.muted, fontWeight: 600, marginBottom: "4px" } }, `原文引用（${askRes.citations.length}）`),
                        ...askRes.citations.map((c: any, idx: number) =>
                          h(
                            "div",
                            { key: idx, style: { ...S.muted, fontSize: "11.5px", marginBottom: "3px" } },
                            `[${c.handle || "E" + (idx + 1)}] ${c.quote}`
                          )
                        )
                      )
                    : null
                )
              : h("div", { style: S.muted }, "直接走随心记后端三档动态召回 + 个人短目录，结果带原文引用。")
          )
        : null
    )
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
  const { data } = useOverview();
  const q1 = data?.counts?.q1 || 0;
  return h(
    "button",
    {
      type: "button",
      title: "在右侧栏展开随心记长期记忆",
      onClick: () => props.onOpen?.(),
      style: {
        display: "inline-flex",
        alignItems: "center",
        gap: "5px",
        height: "28px",
        padding: "0 9px",
        borderRadius: "7px",
        border: "1px solid var(--dsw-alias-border-l1, rgba(128,128,128,0.22))",
        background: "var(--dsw-alias-bg-layer-1, transparent)",
        color: "var(--dsw-alias-label-primary, inherit)",
        fontSize: "12px",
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
              fontWeight: 600,
              padding: "0 5px",
              borderRadius: "999px",
              background: "rgba(239,68,68,0.16)",
              color: "var(--dsw-alias-state-error-primary, #dc2626)",
            },
          },
          String(q1)
        )
      : null
  );
}

function SessionAsideSummary(props: { onOpen?: () => void }) {
  const { data, loading } = useOverview();
  const counts = data?.counts;
  const q1List = (data?.tasks || []).filter((t) => t.quadrant === "Q1").slice(0, 3);
  return h(
    "div",
    { style: { padding: "4px 2px", fontSize: "12px" } },
    loading && !data
      ? h("div", { style: S.muted }, "加载随心记记忆中…")
      : h(
          "div",
          null,
          h(
            "div",
            { style: { display: "flex", justifyContent: "space-between", marginBottom: "6px", color: "var(--dsw-alias-label-secondary, #6b7280)" } },
            h("span", null, `偏好 ${counts?.preferences ?? 0} 条 · 主题 ${counts?.preference_themes ?? 0}`),
            h("span", { style: { color: (counts?.q1 || 0) > 0 ? "var(--dsw-alias-state-error-primary, #dc2626)" : undefined } }, `Q1 ${counts?.q1 ?? 0}`)
          ),
          ...q1List.map((t, i) =>
            h(
              "div",
              { key: t.id || i, style: { marginBottom: "3px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } },
              `• ${t.title}`
            )
          ),
          h(
            "button",
            {
              type: "button",
              onClick: () => props.onOpen?.(),
              style: { ...S.btnGhost, marginTop: "6px", width: "100%", textAlign: "center" },
            },
            "展开右侧记忆面板"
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

  // 1. Register Right Sidebar docked tab type + body + title.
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
      // ignore duplicate registration during hot reload
    }
  }

  ctx.slots.inject("sidebar.right.pane.tab", () =>
    ctx.slots.register({ name: "sidebar.right.pane.tab", key: TAB_ID }, RightSidebarTab)
  );
  ctx.slots.inject("sidebar.right.pane.tab.title", () =>
    ctx.slots.register({ name: "sidebar.right.pane.tab.title", key: TAB_ID }, RightSidebarTabTitle)
  );

  // 2. Register top-right Chat Header toggle button ("随心记" + Q1 badge).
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

  // 3. Register compact live summary inside Session Panel aside.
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

  // 4. Register Left Sidebar global navigation icon + full-page Main panel.
  ctx.slots.inject("main", () =>
    ctx.slots.register({ name: "main", key: PANEL_ID }, MainMemoryPage)
  );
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
