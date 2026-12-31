/* Refined Apple HIG + Linear + Notion + M3 Dark-First Design System & Container-Aware Store */

declare const require: (id: string) => any;
export const React = require("react");
export const { useState, useEffect, useCallback, useMemo, useRef } = React;
export const h = React.createElement;

export const TYPE_META: Record<string, { label: string; color: string; bg: string; border: string }> = {
  preference: { label: "个人偏好", color: "#e5a037", bg: "rgba(229,160,55,0.13)", border: "rgba(229,160,55,0.36)" },
  task: { label: "待办任务", color: "#e85d6b", bg: "rgba(232,93,107,0.13)", border: "rgba(232,93,107,0.36)" },
  semantic: { label: "事实档案", color: "#6e7bf2", bg: "rgba(110,123,242,0.14)", border: "rgba(110,123,242,0.38)" },
  episodic: { label: "事件经历", color: "#34c38f", bg: "rgba(52,195,143,0.13)", border: "rgba(52,195,143,0.36)" },
  note: { label: "原文笔记", color: "#8b949e", bg: "rgba(139,148,158,0.13)", border: "rgba(139,148,158,0.3)" },
};

export const THEME_PALETTE = [
  { color: "#e5a037", bg: "rgba(229,160,55,0.14)", border: "rgba(229,160,55,0.42)" },
  { color: "#34c38f", bg: "rgba(52,195,143,0.14)", border: "rgba(52,195,143,0.42)" },
  { color: "#6e7bf2", bg: "rgba(110,123,242,0.15)", border: "rgba(110,123,242,0.44)" },
  { color: "#38bdf8", bg: "rgba(56,189,248,0.14)", border: "rgba(56,189,248,0.42)" },
  { color: "#f472b6", bg: "rgba(244,114,182,0.14)", border: "rgba(244,114,182,0.42)" },
  { color: "#a78bfa", bg: "rgba(167,139,250,0.14)", border: "rgba(167,139,250,0.42)" },
  { color: "#fb923c", bg: "rgba(251,146,60,0.14)", border: "rgba(251,146,60,0.42)" },
  { color: "#2dd4bf", bg: "rgba(45,212,191,0.14)", border: "rgba(45,212,191,0.42)" },
];

export function quadrantMeta(q: string) {
  if (q === "Q1")
    return {
      short: "Q1",
      label: "Q1 紧急重要",
      color: "#e85d6b",
      text: "#fca5a5",
      bg: "rgba(232,93,107,0.14)",
      border: "rgba(232,93,107,0.34)",
    };
  if (q === "Q2")
    return {
      short: "Q2",
      label: "Q2 重要规划",
      color: "#5b8def",
      text: "#bfdbfe",
      bg: "rgba(91,141,239,0.14)",
      border: "rgba(91,141,239,0.34)",
    };
  if (q === "Q3")
    return {
      short: "Q3",
      label: "Q3 琐事委派",
      color: "#e5a037",
      text: "#fde68a",
      bg: "rgba(229,160,55,0.14)",
      border: "rgba(229,160,55,0.34)",
    };
  return {
    short: "Q4",
    label: "Q4 可暂缓",
    color: "#8b949e",
    text: "#cbd5e1",
    bg: "rgba(139,148,158,0.14)",
    border: "rgba(139,148,158,0.28)",
  };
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

const CSS_ID = "sxj-dsh-ui-styles-v5-3";
const STYLES = `
.sxj-root {
  --sxj-floor: var(--dsw-alias-bg-base, #0c0e12);
  --sxj-surface-1: var(--dsw-alias-bg-layer-1, #13161c);
  --sxj-surface-2: var(--dsw-alias-bg-layer-2, #1b1f27);
  --sxj-hairline: var(--dsw-alias-border-l1, rgba(255,255,255,0.07));
  --sxj-hairline-strong: var(--dsw-alias-border-l2, rgba(255,255,255,0.13));
  --sxj-text-1: var(--dsw-alias-label-primary, #f0f2f5);
  --sxj-text-2: var(--dsw-alias-label-secondary, #9aa2b1);
  --sxj-text-3: var(--dsw-alias-label-tertiary, #687080);
  --sxj-accent: #6e7bf2;

  display: flex; flex-direction: column; width: 100%; height: 100%;
  min-width: 0; min-height: 0; box-sizing: border-box; overflow: hidden;
  background: var(--sxj-floor); color: var(--sxj-text-1);
  font-family: var(--dsh-font-family-text, -apple-system, BlinkMacSystemFont, "PingFang SC", "Inter", sans-serif);
  font-size: 14px; line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}
.sxj-root * { box-sizing: border-box; }
.sxj-num { font-variant-numeric: tabular-nums; }

.sxj-topbar {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  height: 48px; padding: 0 20px; flex-shrink: 0;
  border-bottom: 1px solid var(--sxj-hairline);
  background: var(--sxj-floor);
}
.sxj-brand {
  display: inline-flex; align-items: center; gap: 9px; flex-shrink: 0;
}
.sxj-brand-icon {
  width: 24px; height: 24px; border-radius: 7px; color: #fff;
  display: flex; align-items: center; justify-content: center;
  background: linear-gradient(135deg, #5b6af0, #7c5ef6);
}
.sxj-tabs {
  display: flex; align-items: center; gap: 4px; overflow-x: auto; scrollbar-width: none;
}
.sxj-tabs::-webkit-scrollbar { display: none; }
.sxj-tab {
  display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0;
  padding: 5px 12px; border-radius: 8px; border: 1px solid transparent;
  background: transparent; color: var(--sxj-text-2);
  font-size: 13px; font-weight: 500; cursor: pointer; transition: all 140ms ease;
}
.sxj-tab:hover { color: var(--sxj-text-1); background: rgba(255,255,255,0.05); }
.sxj-tab.active {
  color: var(--sxj-text-1); font-weight: 600;
  background: rgba(110,123,242,0.16);
  border-color: rgba(110,123,242,0.34);
}
.sxj-body {
  flex: 1; min-height: 0; display: flex; flex-direction: column; overflow: hidden;
}
.sxj-scroll {
  flex: 1; min-height: 0; overflow-y: auto; overflow-x: hidden;
}
.sxj-scroll::-webkit-scrollbar { width: 5px; height: 5px; }
.sxj-scroll::-webkit-scrollbar-thumb { background: rgba(255,255,255,0.14); border-radius: 999px; }

.sxj-seg {
  display: inline-flex; align-items: center; gap: 2px; padding: 2px; border-radius: 8px;
  background: rgba(255,255,255,0.05); border: 1px solid var(--sxj-hairline);
}
.sxj-seg-btn {
  padding: 4px 10px; border-radius: 6px; border: none; background: transparent;
  color: var(--sxj-text-2); font-size: 12px; font-weight: 500;
  cursor: pointer; transition: all 120ms ease; white-space: nowrap;
}
.sxj-seg-btn:hover { color: var(--sxj-text-1); }
.sxj-seg-btn.active {
  background: var(--sxj-surface-2); color: var(--sxj-text-1); font-weight: 600;
  box-shadow: 0 1px 3px rgba(0,0,0,0.28);
}

.sxj-pill {
  display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0;
  padding: 5px 12px; border-radius: 999px; border: 1px solid var(--sxj-hairline);
  background: transparent; color: var(--sxj-text-2);
  font-size: 13px; font-weight: 500; cursor: pointer; transition: all 130ms ease;
  white-space: nowrap;
}
.sxj-pill:hover { color: var(--sxj-text-1); background: rgba(255,255,255,0.04); }

.sxj-input {
  width: 100%; min-width: 0; padding: 9px 12px; border-radius: 9px;
  border: 1px solid var(--sxj-hairline-strong);
  background: var(--sxj-surface-1); color: var(--sxj-text-1);
  font-size: 13.5px; line-height: 1.45; outline: none; transition: border-color 140ms ease;
}
.sxj-input:focus { border-color: var(--sxj-accent); }
.sxj-input::placeholder { color: var(--sxj-text-3); }

.sxj-btn-primary {
  display: inline-flex; align-items: center; justify-content: center; gap: 5px;
  padding: 8px 15px; border-radius: 9px; border: none; flex-shrink: 0;
  background: #5b6af0; color: #ffffff;
  font-size: 13px; font-weight: 600; cursor: pointer; white-space: nowrap;
  transition: background 130ms ease;
}
.sxj-btn-primary:hover:not(:disabled) { background: #6e7bf2; }
.sxj-btn-primary:disabled { opacity: 0.5; cursor: not-allowed; }

.sxj-btn-amber {
  display: inline-flex; align-items: center; justify-content: center; gap: 4px;
  padding: 5px 11px; border-radius: 7px; border: none; flex-shrink: 0;
  background: #e5a037; color: #0c0e12;
  font-size: 12px; font-weight: 700; cursor: pointer; white-space: nowrap;
}

.sxj-btn-ghost {
  display: inline-flex; align-items: center; justify-content: center; gap: 4px;
  padding: 5px 10px; border-radius: 7px; flex-shrink: 0;
  border: 1px solid var(--sxj-hairline); background: transparent;
  color: var(--sxj-text-2); font-size: 12px; font-weight: 500; cursor: pointer;
  white-space: nowrap; transition: all 130ms ease;
}
.sxj-btn-ghost:hover:not(:disabled) {
  color: var(--sxj-text-1); background: rgba(255,255,255,0.05); border-color: var(--sxj-hairline-strong);
}

.sxj-profile-tag {
  display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px;
  border-radius: 7px; font-size: 12.5px; color: #cfd5df;
  background: rgba(255,255,255,0.048); border: 1px solid rgba(255,255,255,0.06);
  transition: all 130ms ease;
}
.sxj-profile-tag:hover {
  color: #ffffff; background: rgba(255,255,255,0.08); border-color: var(--sxj-hairline-strong);
}
.sxj-trait-pill {
  display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px;
  border-radius: 999px; font-size: 11.5px; font-weight: 500;
  color: #c7d2fe; background: rgba(110,123,242,0.13); border: 1px solid rgba(110,123,242,0.26);
  white-space: nowrap; transition: all 120ms ease;
}
.sxj-trait-pill:hover { background: rgba(110,123,242,0.22); border-color: rgba(110,123,242,0.45); }
.sxj-trait-del {
  border: none; background: transparent; color: rgba(199,210,254,0.65);
  cursor: pointer; padding: 0 1px; font-size: 11px; line-height: 1; display: none;
}
.sxj-trait-pill:hover .sxj-trait-del { display: inline; }
.sxj-trait-del:hover { color: #ffffff; }

.sxj-portrait-sec {
  padding: 8px 11px; border-radius: 8px; cursor: pointer;
  background: rgba(255,255,255,0.024); border: 1px solid var(--sxj-hairline);
  transition: background 120ms ease, border-color 120ms ease;
}
.sxj-portrait-sec:hover {
  background: rgba(255,255,255,0.048); border-color: var(--sxj-hairline-strong);
}
.sxj-portrait-sec .sxj-sec-ops { opacity: 0; transition: opacity 120ms ease; display: inline-flex; gap: 4px; }
.sxj-portrait-sec:hover .sxj-sec-ops { opacity: 1; }
.sxj-headline-edit {
  cursor: pointer; border-radius: 6px; padding: 2px 4px; margin: -2px -4px;
  transition: background 120ms ease;
}
.sxj-headline-edit:hover { background: rgba(110,123,242,0.12); }
.sxj-profile-tag .sxj-tag-actions { opacity: 0; transition: opacity 120ms ease; display: inline-flex; gap: 2px; }
.sxj-profile-tag:hover .sxj-tag-actions { opacity: 1; }

.sxj-micro-btn {
  border: none; background: transparent; color: var(--sxj-text-3);
  cursor: pointer; padding: 2px 4px; font-size: 12px; border-radius: 4px; line-height: 1;
}
.sxj-micro-btn:hover { color: var(--sxj-text-1); background: rgba(255,255,255,0.1); }

.sxj-row {
  padding: 10px 12px; border-radius: 9px; cursor: pointer;
  border-bottom: 1px solid rgba(255,255,255,0.04);
  transition: background 120ms ease;
}
.sxj-row:hover { background: rgba(255,255,255,0.04); }
.sxj-row.selected { background: rgba(110,123,242,0.11); border-bottom-color: transparent; }

.sxj-dot-grid {
  background-color: #0b0d12;
  background-image: radial-gradient(rgba(255,255,255,0.10) 1px, transparent 1px);
  background-size: 24px 24px;
}
.sxj-hud-pill {
  display: inline-flex; align-items: center; gap: 4px; padding: 4px 8px;
  border-radius: 10px; background: rgba(18,21,28,0.88); backdrop-filter: blur(12px);
  border: 1px solid var(--sxj-hairline-strong); box-shadow: 0 8px 28px rgba(0,0,0,0.4);
}
.sxj-modal-backdrop {
  position: fixed; inset: 0; z-index: 9999; background: rgba(4,6,10,0.68);
  backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; padding: 16px;
}
.sxj-modal {
  width: 100%; max-width: 520px; max-height: 82vh; overflow-y: auto; border-radius: 13px; padding: 18px 20px;
  background: var(--sxj-surface-1); border: 1px solid var(--sxj-hairline-strong);
  box-shadow: 0 24px 64px rgba(0,0,0,0.55); color: var(--sxj-text-1);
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

/** Real container-width hook so both Main panel AND maximized RightSidebarTab adapt automatically! */
export function useContainerWidth(ref: { current: any }, fallback = 960): number {
  const [width, setWidth] = useState(fallback);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => {
      const w = el.getBoundingClientRect?.().width || el.clientWidth || fallback;
      if (w > 0) setWidth(Math.round(w));
    };
    update();
    if (typeof ResizeObserver !== "undefined") {
      const ro = new ResizeObserver(update);
      ro.observe(el);
      return () => ro.disconnect();
    }
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, [ref, fallback]);
  return width;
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
      strokeWidth: 1.8,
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
