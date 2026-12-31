/* Minimal 4-Page DeepSeek Harness Memory Shell (我的记忆 | 待办 | 图谱 | 数据飞轮) */

import {
  h,
  useState,
  useCallback,
  MemoryIcon,
  CheckIcon,
  GraphIcon,
  FlywheelIcon,
  sxjStore,
  useSxjStore,
} from "./theme-and-store";
import { MyMemoryPage } from "./memory-page";
import { TasksCalendarPage } from "./tasks-calendar-page";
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

function MemoryAppShell(props: { wide?: boolean }) {
  const store = useSxjStore();
  const [tab, setTab] = useState("memory"); // "memory" | "tasks" | "graph" | "flywheel"

  const readyPoolCount = (store.flywheel?.pool?.domain_pools || []).filter((p: any) => p.ready).length;

  const handleRefresh = useCallback(() => {
    void sxjStore.refreshOverview();
    if (tab === "tasks" && store.calendarRange.start) {
      void sxjStore.refreshCalendar(store.calendarRange.start, store.calendarRange.end);
    }
    if (tab === "graph") void sxjStore.refreshGraph();
    if (tab === "flywheel") void sxjStore.refreshFlywheel();
  }, [tab, store.calendarRange]);

  const nav = [
    { id: "memory", label: "我的记忆", icon: h(MemoryIcon, { size: 14 }) },
    { id: "tasks", label: "待办", icon: h(CheckIcon, { size: 14 }) },
    { id: "graph", label: "图谱", icon: h(GraphIcon, { size: 14 }) },
    { id: "flywheel", label: "数据飞轮", icon: h(FlywheelIcon, { size: 14 }), dot: readyPoolCount > 0 },
  ];

  return h(
    "div",
    { className: "sxj-root" },
    // Ultra-clean top bar matching our 4 mockups
    h(
      "div",
      { className: "sxj-topbar" },
      h(
        "div",
        { className: "sxj-brand" },
        h("div", { className: "sxj-brand-icon" }, h(MemoryIcon, { size: 15 })),
        props.wide ? h("span", { style: { fontWeight: 700, fontSize: "13.5px" } }, "随心记") : null
      ),
      h(
        "div",
        { className: "sxj-tabs" },
        ...nav.map((n) =>
          h(
            "button",
            {
              key: n.id,
              className: `sxj-tab ${tab === n.id ? "active" : ""}`,
              onClick: () => setTab(n.id),
            },
            n.icon,
            h("span", null, n.label),
            n.dot
              ? h("span", { style: { width: "6px", height: "6px", borderRadius: "999px", background: "#f59e0b" } })
              : null
          )
        )
      ),
      h(
        "button",
        { className: "sxj-btn-ghost", onClick: handleRefresh, disabled: store.overviewLoading, title: "刷新数据" },
        store.overviewLoading ? "…" : "↻"
      )
    ),

    // Main View Body
    h(
      "div",
      { className: "sxj-body" },
      tab === "memory" ? h(MyMemoryPage, { wide: props.wide }) : null,
      tab === "tasks" ? h(TasksCalendarPage, { wide: props.wide }) : null,
      tab === "graph" ? h(MemoryGraphView, null) : null,
      tab === "flywheel" ? h(FlywheelStudioView, { wide: props.wide }) : null
    ),

    h(MemoryHistoryModal, null)
  );
}

function RightSidebarTab() {
  return h(MemoryAppShell, { wide: false });
}

function RightSidebarTabTitle() {
  return h("span", { style: { display: "inline-flex", alignItems: "center", gap: "5px" } }, h(MemoryIcon, { size: 13 }), "随心记");
}

function MainMemoryPage() {
  return h("div", { style: { height: "100%", width: "100%", overflow: "hidden" } }, h(MemoryAppShell, { wide: true }));
}

function HeaderMemoryButton(props: { onOpen?: () => void }) {
  const store = useSxjStore();
  const q1 = store.overview?.counts?.q1 || 0;
  return h(
    "button",
    {
      type: "button",
      title: "打开随心记（我的记忆 / 待办周历 / 无限图谱 / 数据飞轮）",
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
  const counts = store.overview?.counts;
  const q1List = (store.overview?.tasks || []).filter((t: any) => t.quadrant === "Q1").slice(0, 3);
  return h(
    "div",
    { style: { padding: "4px 2px", fontSize: "12px" } },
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
