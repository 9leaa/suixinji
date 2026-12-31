/* Shared dark-glass design system (#0D1017), SVG icons, and reactive multi-page store */

declare const require: (id: string) => any;
export const React = require("react");
export const { useState, useEffect, useCallback, useMemo, useRef } = React;
export const h = React.createElement;

export const TYPE_META: Record<string, { label: string; color: string; bg: string }> = {
  preference: { label: "个人偏好", color: "#f59e0b", bg: "rgba(245,158,11,0.14)" },
  task: { label: "待办任务", color: "#f43f5e", bg: "rgba(244,63,94,0.14)" },
  semantic: { label: "事实档案", color: "#6366f1", bg: "rgba(99,102,241,0.15)" },
  episodic: { label: "事件经历", color: "#10b981", bg: "rgba(16,185,129,0.15)" },
  note: { label: "原文笔记", color: "#64748b", bg: "rgba(100,116,139,0.14)" },
};

export const THEME_PALETTE = [
  { color: "#f59e0b", bg: "rgba(245,158,11,0.11)", border: "rgba(245,158,11,0.38)" },
  { color: "#10b981", bg: "rgba(16,185,129,0.11)", border: "rgba(16,185,129,0.38)" },
  { color: "#6366f1", bg: "rgba(99,102,241,0.12)", border: "rgba(99,102,241,0.40)" },
  { color: "#06b6d4", bg: "rgba(6,182,212,0.11)", border: "rgba(6,182,212,0.38)" },
  { color: "#ec4899", bg: "rgba(236,72,153,0.11)", border: "rgba(236,72,153,0.38)" },
  { color: "#8b5cf6", bg: "rgba(139,92,246,0.11)", border: "rgba(139,92,246,0.38)" },
  { color: "#f97316", bg: "rgba(249,115,22,0.11)", border: "rgba(249,115,22,0.38)" },
  { color: "#14b8a6", bg: "rgba(20,184,166,0.11)", border: "rgba(20,184,166,0.38)" },
];

export function quadrantMeta(q: string) {
  if (q === "Q1") return { short: "Q1", label: "Q1 紧急重要", color: "#ef4444", bg: "rgba(239,68,68,0.16)", border: "rgba(239,68,68,0.42)" };
  if (q === "Q2") return { short: "Q2", label: "Q2 重要规划", color: "#6366f1", bg: "rgba(99,102,241,0.16)", border: "rgba(99,102,241,0.42)" };
  if (q === "Q3") return { short: "Q3", label: "Q3 琐事委派", color: "#f59e0b", bg: "rgba(245,158,11,0.16)", border: "rgba(245,158,11,0.42)" };
  return { short: "Q4", label: "Q4 可暂缓", color: "#64748b", bg: "rgba(100,116,139,0.16)", border: "rgba(100,116,139,0.36)" };
}

export function formatDue(due: string): string {
  if (!due) return "";
  return due.replace("T", " ").replace("+08:00", "").slice(0, 16);
}

export function friendlyError(msg: string): string {
  if (/embedding unavailable|503/i.test(msg)) {
    return "4090 向量检索服务暂时离线，请稍后重试。";
  }
  return msg;
}

const CSS_ID = "sxj-dsh-ui-styles-v4";
const STYLES = `
.sxj-root {
  display: flex; flex-direction: column; width: 100%; height: 100%;
  min-width: 0; min-height: 0; box-sizing: border-box; overflow: hidden;
  background: var(--dsw-alias-bg-base, #0d1017);
  color: var(--dsw-alias-label-primary, #e5e7eb);
  font-family: var(--dsh-font-family-text, -apple-system, BlinkMacSystemFont, "PingFang SC", "Segoe UI", sans-serif);
  font-size: 13px; line-height: 1.5;
}
.sxj-root * { box-sizing: border-box; }
.sxj-topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 10px 16px; flex-shrink: 0;
  border-bottom: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.14));
  background: var(--dsw-alias-bg-base, #0d1017);
}
.sxj-brand {
  display: inline-flex; align-items: center; gap: 8px; flex-shrink: 0;
}
.sxj-brand-icon {
  width: 26px; height: 26px; border-radius: 8px; color: #fff;
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 55%, #06b6d4 100%);
  box-shadow: 0 3px 12px rgba(99,102,241,0.34);
}
.sxj-tabs {
  display: flex; align-items: center; gap: 4px; overflow-x: auto; scrollbar-width: none;
}
.sxj-tabs::-webkit-scrollbar { display: none; }
.sxj-tab {
  display: inline-flex; align-items: center; gap: 5px; flex-shrink: 0;
  padding: 6px 12px; border-radius: 9px; border: 1px solid transparent;
  background: transparent; color: var(--dsw-alias-label-secondary, #94a3b8);
  font-size: 12.5px; font-weight: 500; cursor: pointer; transition: all 140ms ease;
}
.sxj-tab:hover {
  color: var(--dsw-alias-label-primary, #f8fafc);
  background: rgba(148,163,184,0.09);
}
.sxj-tab.active {
  color: var(--dsw-alias-label-primary, #ffffff); font-weight: 600;
  background: rgba(99,102,241,0.18);
  border-color: rgba(99,102,241,0.42);
  box-shadow: 0 0 14px rgba(99,102,241,0.16);
}
.sxj-body {
  flex: 1; min-height: 0; display: flex; flex-direction: column; overflow: hidden;
}
.sxj-scroll {
  flex: 1; overflow-y: auto; overflow-x: hidden; padding: 14px 16px 22px;
}
.sxj-scroll::-webkit-scrollbar { width: 5px; }
.sxj-scroll::-webkit-scrollbar-thumb { background: rgba(148,163,184,0.22); border-radius: 999px; }
.sxj-panel {
  background: var(--dsw-alias-bg-layer-1, #141923);
  border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.14));
  border-radius: 13px; padding: 12px 14px;
}
.sxj-seg {
  display: inline-flex; align-items: center; gap: 2px; padding: 2px; border-radius: 8px;
  background: rgba(148,163,184,0.10); border: 1px solid rgba(148,163,184,0.14);
}
.sxj-seg-btn {
  padding: 3px 9px; border-radius: 6px; border: none; background: transparent;
  color: var(--dsw-alias-label-secondary, #94a3b8); font-size: 11.5px; font-weight: 500;
  cursor: pointer; transition: all 120ms ease; white-space: nowrap;
}
.sxj-seg-btn.active {
  background: rgba(99,102,241,0.28); color: #ffffff; font-weight: 600;
}
.sxj-input {
  width: 100%; min-width: 0; padding: 8px 11px; border-radius: 9px;
  border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.22));
  background: var(--dsw-alias-bg-base, #0d1017);
  color: var(--dsw-alias-label-primary, #f1f5f9); font-size: 12.5px; outline: none;
}
.sxj-input:focus { border-color: #6366f1; box-shadow: 0 0 0 3px rgba(99,102,241,0.18); }
.sxj-btn-primary {
  display: inline-flex; align-items: center; justify-content: center; gap: 5px;
  padding: 7px 14px; border-radius: 9px; border: none; flex-shrink: 0;
  background: linear-gradient(135deg, #4f46e5, #6366f1); color: #ffffff;
  font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap;
  box-shadow: 0 3px 12px rgba(79,70,229,0.32); transition: opacity 130ms ease;
}
.sxj-btn-primary:hover:not(:disabled) { opacity: 0.92; }
.sxj-btn-primary:disabled { opacity: 0.5; cursor: not-allowed; }
.sxj-btn-amber {
  display: inline-flex; align-items: center; justify-content: center; gap: 5px;
  padding: 6px 13px; border-radius: 8px; border: none; flex-shrink: 0;
  background: linear-gradient(135deg, #f59e0b, #ea580c); color: #111827;
  font-size: 12px; font-weight: 700; cursor: pointer; white-space: nowrap;
  box-shadow: 0 4px 14px rgba(245,158,11,0.34);
}
.sxj-btn-ghost {
  display: inline-flex; align-items: center; justify-content: center; gap: 4px;
  padding: 5px 9px; border-radius: 8px; flex-shrink: 0;
  border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.20));
  background: transparent; color: var(--dsw-alias-label-secondary, #94a3b8);
  font-size: 11.5px; cursor: pointer; white-space: nowrap; transition: all 130ms ease;
}
.sxj-btn-ghost:hover:not(:disabled) {
  color: var(--dsw-alias-label-primary, #ffffff); border-color: rgba(99,102,241,0.45);
  background: rgba(148,163,184,0.09);
}
.sxj-muted { color: var(--dsw-alias-label-secondary, #94a3b8); font-size: 12px; }
.sxj-profile-chip {
  display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px;
  border-radius: 8px; font-size: 12px;
  background: rgba(148,163,184,0.08); border: 1px solid rgba(148,163,184,0.16);
  transition: border-color 130ms ease;
}
.sxj-profile-chip:hover { border-color: rgba(99,102,241,0.42); }
.sxj-micro-btn {
  border: none; background: transparent; color: var(--dsw-alias-label-secondary, #94a3b8);
  cursor: pointer; padding: 1px 3px; font-size: 11.5px; border-radius: 4px; line-height: 1;
}
.sxj-micro-btn:hover { color: #ffffff; background: rgba(148,163,184,0.18); }
.sxj-tile {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  padding: 11px 14px; border-radius: 11px; cursor: pointer; transition: all 150ms ease;
  border: 1px solid rgba(148,163,184,0.16); background: rgba(148,163,184,0.05);
}
.sxj-tile:hover { transform: translateY(-1px); }
.sxj-item-row {
  padding: 8px 11px; border-radius: 9px; cursor: pointer; transition: background 130ms ease;
}
.sxj-item-row:hover { background: rgba(148,163,184,0.08); }
.sxj-item-row.selected { background: rgba(99,102,241,0.12); }
.sxj-dot-grid {
  background-color: #0b0e14;
  background-image: radial-gradient(rgba(148,163,184,0.18) 1px, transparent 1px);
  background-size: 22px 22px;
}
.sxj-hud-pill {
  display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px;
  border-radius: 10px; background: rgba(15,19,29,0.82); backdrop-filter: blur(10px);
  border: 1px solid rgba(148,163,184,0.20); box-shadow: 0 8px 24px rgba(0,0,0,0.34);
}
.sxj-modal-backdrop {
  position: fixed; inset: 0; z-index: 9999; background: rgba(2,6,23,0.66);
  backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; padding: 16px;
}
.sxj-modal {
  width: 100%; max-width: 540px; max-height: 82vh; overflow-y: auto; border-radius: 14px; padding: 16px 18px;
  background: var(--dsw-alias-bg-overlay, #141923);
  border: 1px solid rgba(148,163,184,0.24); box-shadow: 0 24px 60px rgba(0,0,0,0.5);
  color: var(--dsw-alias-label-primary, #f1f5f9);
}
`;

export function ensureStyles() {
  if (typeof document === "undefined") return;
  if (document.getElementById(CSS_ID)) return;
  const el = document.createElement("style");
  el.id = CSS_ID;
  el.textContent = STYLES;
  document.head.appendChild(el);
}

function svgIcon(size: number, paths: any[]) {
  return h(
    "svg",
    {
      width: size,
      height: size,
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      strokeWidth: 1.85,
      strokeLinecap: "round",
      strokeLinejoin: "round",
      style: { flexShrink: 0, display: "block" },
    },
    ...paths
  );
}

export function MemoryIcon(props: { size?: number }) {
  return svgIcon(props?.size || 15, [
    h("path", { d: "M12 3a6 6 0 0 0-6 6c0 2.2 1.2 4.1 3 5.2V17a1 1 0 0 0 1 1h4a1 1 0 0 0 1-1v-2.8c1.8-1.1 3-3 3-5.2a6 6 0 0 0-6-6Z" }),
    h("path", { d: "M9.5 21h5" }),
  ]);
}
export function CheckIcon(props: { size?: number }) {
  return svgIcon(props?.size || 14, [
    h("rect", { x: 3, y: 3, width: 18, height: 18, rx: 4 }),
    h("path", { d: "M8.5 12.2l2.4 2.4 4.8-5.2" }),
  ]);
}
export function GraphIcon(props: { size?: number }) {
  return svgIcon(props?.size || 14, [
    h("circle", { cx: 12, cy: 5, r: 2.5 }),
    h("circle", { cx: 5, cy: 18, r: 2.5 }),
    h("circle", { cx: 19, cy: 18, r: 2.5 }),
    h("path", { d: "M10.5 7.2 6.5 15.8M13.5 7.2l4 8.6M7.5 18h9" }),
  ]);
}
export function FlywheelIcon(props: { size?: number }) {
  return svgIcon(props?.size || 14, [
    h("path", { d: "M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" }),
    h("path", { d: "M3 3v5h5" }),
    h("path", { d: "M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" }),
    h("path", { d: "M16 16h5v5" }),
  ]);
}

export const sxjStore = {
  overview: null as any,
  overviewLoading: false,
  overviewError: "",
  taskStatus: "todo",

  graph: null as any,
  graphLoading: false,
  graphError: "",
  graphTypeFilter: "",

  flywheel: null as any,
  flywheelLoading: false,
  flywheelError: "",

  calendar: null as any,
  calendarLoading: false,
  calendarError: "",
  calendarRange: { start: "", end: "" },

  historyCache: {} as Record<string, { loading: boolean; error: string; versions: any[] }>,
  historyModal: null as null | { memoryId: string; title: string; loading: boolean; error: string; versions: any[] },

  listeners: new Set<() => void>(),
  notify() {
    for (const fn of sxjStore.listeners) {
      try {
        fn();
      } catch {
        // ignore
      }
    }
  },

  async refreshOverview(taskStatus?: string) {
    if (taskStatus) sxjStore.taskStatus = taskStatus;
    sxjStore.overviewLoading = true;
    sxjStore.overviewError = "";
    sxjStore.notify();
    try {
      const qs = new URLSearchParams({ subject: "user", task_status: sxjStore.taskStatus });
      const resp = await fetch(`/api/suixinji/overview?${qs.toString()}`, { credentials: "same-origin" });
      const json = await resp.json();
      if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
      sxjStore.overview = json;
    } catch (e: any) {
      sxjStore.overviewError = friendlyError(String(e?.message || e || "加载失败"));
    } finally {
      sxjStore.overviewLoading = false;
      sxjStore.notify();
    }
  },

  async refreshCalendar(start: string, end: string) {
    sxjStore.calendarRange = { start, end };
    sxjStore.calendarLoading = true;
    sxjStore.calendarError = "";
    sxjStore.notify();
    try {
      const qs = new URLSearchParams({ start, end });
      const resp = await fetch(`/api/suixinji/calendar?${qs.toString()}`, { credentials: "same-origin" });
      const json = await resp.json();
      if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
      sxjStore.calendar = json;
    } catch (e: any) {
      sxjStore.calendarError = String(e?.message || e || "日历加载失败");
    } finally {
      sxjStore.calendarLoading = false;
      sxjStore.notify();
    }
  },

  async refreshGraph(memoryType?: string) {
    if (typeof memoryType === "string") sxjStore.graphTypeFilter = memoryType;
    sxjStore.graphLoading = true;
    sxjStore.graphError = "";
    sxjStore.notify();
    try {
      const qs = new URLSearchParams({ limit: "65" });
      if (sxjStore.graphTypeFilter) qs.set("memory_type", sxjStore.graphTypeFilter);
      const resp = await fetch(`/api/suixinji/graph?${qs.toString()}`, { credentials: "same-origin" });
      const json = await resp.json();
      if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
      sxjStore.graph = json;
    } catch (e: any) {
      sxjStore.graphError = String(e?.message || e || "图谱加载失败");
    } finally {
      sxjStore.graphLoading = false;
      sxjStore.notify();
    }
  },

  async refreshFlywheel() {
    sxjStore.flywheelLoading = true;
    sxjStore.flywheelError = "";
    sxjStore.notify();
    try {
      const resp = await fetch("/api/suixinji/flywheel", { credentials: "same-origin" });
      const json = await resp.json();
      if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
      sxjStore.flywheel = json;
    } catch (e: any) {
      sxjStore.flywheelError = String(e?.message || e || "飞轮加载失败");
    } finally {
      sxjStore.flywheelLoading = false;
      sxjStore.notify();
    }
  },

  async fetchHistoryInline(memoryId: string) {
    if (!memoryId) return;
    if (sxjStore.historyCache[memoryId]?.versions?.length) return;
    sxjStore.historyCache[memoryId] = { loading: true, error: "", versions: [] };
    sxjStore.notify();
    try {
      const resp = await fetch(`/api/suixinji/history?id=${encodeURIComponent(memoryId)}`, {
        credentials: "same-origin",
      });
      const json = await resp.json();
      if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
      sxjStore.historyCache[memoryId] = {
        loading: false,
        error: "",
        versions: Array.isArray(json.versions) ? json.versions : [],
      };
    } catch (e: any) {
      sxjStore.historyCache[memoryId] = { loading: false, error: String(e?.message || e), versions: [] };
    } finally {
      sxjStore.notify();
    }
  },

  async openHistory(memoryId: string, title = "") {
    sxjStore.historyModal = { memoryId, title, loading: true, error: "", versions: [] };
    sxjStore.notify();
    await sxjStore.fetchHistoryInline(memoryId);
    const cached = sxjStore.historyCache[memoryId];
    if (sxjStore.historyModal?.memoryId === memoryId && cached) {
      sxjStore.historyModal = {
        memoryId,
        title: title || cached.versions?.[0]?.title || memoryId,
        loading: false,
        error: cached.error,
        versions: cached.versions,
      };
      sxjStore.notify();
    }
  },

  closeHistory() {
    sxjStore.historyModal = null;
    sxjStore.notify();
  },
};

export function useSxjStore() {
  const [, setTick] = useState(0);
  useEffect(() => {
    ensureStyles();
    const onChange = () => setTick((n: number) => n + 1);
    sxjStore.listeners.add(onChange);
    if (!sxjStore.overview && !sxjStore.overviewLoading) {
      void sxjStore.refreshOverview();
    }
    return () => {
      sxjStore.listeners.delete(onChange);
    };
  }, []);
  return sxjStore;
}
