/* Shared design system, scoped CSS injection, SVG icons, and reactive multi-view store */

declare const require: (id: string) => any;
export const React = require("react");
export const { useState, useEffect, useCallback, useMemo } = React;
export const h = React.createElement;

export const TYPE_META: Record<string, { label: string; color: string; bg: string; glow: string }> = {
  preference: { label: "个人偏好", color: "#f59e0b", bg: "rgba(245,158,11,0.14)", glow: "rgba(245,158,11,0.35)" },
  task: { label: "四象限待办", color: "#f43f5e", bg: "rgba(244,63,94,0.14)", glow: "rgba(244,63,94,0.35)" },
  semantic: { label: "事实档案", color: "#6366f1", bg: "rgba(99,102,241,0.15)", glow: "rgba(99,102,241,0.35)" },
  episodic: { label: "事件经历", color: "#10b981", bg: "rgba(16,185,129,0.15)", glow: "rgba(16,185,129,0.35)" },
  note: { label: "原文笔记", color: "#64748b", bg: "rgba(100,116,139,0.14)", glow: "rgba(100,116,139,0.28)" },
};

export const THEME_COLORS = [
  "#6366f1", "#10b981", "#f59e0b", "#ec4899", "#06b6d4", "#8b5cf6", "#f97316", "#14b8a6",
];

export function quadrantMeta(q: string) {
  if (q === "Q1") return { label: "Q1 重要紧急", color: "#ef4444", bg: "rgba(239,68,68,0.13)", border: "rgba(239,68,68,0.35)" };
  if (q === "Q2") return { label: "Q2 重要不紧急", color: "#3b82f6", bg: "rgba(59,130,246,0.13)", border: "rgba(59,130,246,0.35)" };
  if (q === "Q3") return { label: "Q3 紧急不重要", color: "#f59e0b", bg: "rgba(245,158,11,0.14)", border: "rgba(245,158,11,0.35)" };
  return { label: "Q4 可暂缓", color: "#64748b", bg: "rgba(100,116,139,0.14)", border: "rgba(100,116,139,0.3)" };
}

export function formatDue(due: string): string {
  if (!due) return "";
  return due.replace("T", " ").replace("+08:00", "").slice(0, 16);
}

const CSS_ID = "sxj-dsh-ui-styles-v2";
const STYLES = `
.sxj-root {
  display: flex; flex-direction: column; width: 100%; height: 100%;
  min-width: 0; min-height: 0; box-sizing: border-box; overflow: hidden;
  background: var(--dsw-alias-bg-base, #0f1117);
  color: var(--dsw-alias-label-primary, #e5e7eb);
  font-family: var(--dsh-font-family-text, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif);
  font-size: 13px; line-height: 1.5;
}
.sxj-root * { box-sizing: border-box; }
.sxj-header {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  padding: 12px 14px 10px; flex-shrink: 0;
  border-bottom: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.16));
  background: linear-gradient(180deg, rgba(99,102,241,0.08) 0%, transparent 100%);
}
.sxj-brand-badge {
  width: 30px; height: 30px; border-radius: 9px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center; color: #fff;
  background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 55%, #06b6d4 100%);
  box-shadow: 0 4px 14px rgba(99,102,241,0.34);
}
.sxj-live-dot {
  display: inline-block; width: 7px; height: 7px; border-radius: 999px;
  background: #10b981; box-shadow: 0 0 0 3px rgba(16,185,129,0.22);
  margin-right: 5px; vertical-align: middle;
}
.sxj-nav {
  display: flex; gap: 4px; padding: 8px 12px; flex-shrink: 0; overflow-x: auto;
  border-bottom: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.14));
  background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.04));
  scrollbar-width: none;
}
.sxj-nav::-webkit-scrollbar { display: none; }
.sxj-nav-btn {
  display: inline-flex; align-items: center; gap: 5px; flex-shrink: 0;
  padding: 5px 10px; border-radius: 8px; border: 1px solid transparent;
  background: transparent; color: var(--dsw-alias-label-secondary, #94a3b8);
  font-size: 12px; font-weight: 500; cursor: pointer; transition: all 140ms ease;
}
.sxj-nav-btn:hover {
  background: var(--dsw-alias-interactive-bg-hover, rgba(148,163,184,0.10));
  color: var(--dsw-alias-label-primary, #f8fafc);
}
.sxj-nav-btn.active {
  background: linear-gradient(135deg, rgba(99,102,241,0.18), rgba(6,182,212,0.12));
  border-color: rgba(99,102,241,0.38);
  color: var(--dsw-alias-label-primary, #f8fafc);
  font-weight: 600;
}
.sxj-badge {
  font-size: 10.5px; padding: 0 5px; border-radius: 999px; font-weight: 600;
  background: rgba(148,163,184,0.18); color: inherit; line-height: 16px;
}
.sxj-scroll {
  flex: 1; overflow-y: auto; overflow-x: hidden; padding: 14px 14px 28px;
}
.sxj-scroll::-webkit-scrollbar { width: 6px; }
.sxj-scroll::-webkit-scrollbar-thumb {
  background: rgba(148,163,184,0.22); border-radius: 999px;
}
.sxj-card {
  background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.05));
  border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.15));
  border-radius: 12px; padding: 12px 14px; margin-bottom: 12px;
  transition: border-color 150ms ease, transform 150ms ease;
}
.sxj-card-hover:hover {
  border-color: rgba(99,102,241,0.42);
}
.sxj-kpi-grid {
  display: grid; gap: 10px; margin-bottom: 12px;
}
.sxj-kpi {
  position: relative; overflow: hidden; border-radius: 12px; padding: 11px 12px;
  background: var(--dsw-alias-bg-layer-1, rgba(148,163,184,0.06));
  border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.15));
}
.sxj-kpi-bar {
  position: absolute; top: 0; left: 0; right: 0; height: 2.5px;
}
.sxj-input {
  width: 100%; min-width: 0; padding: 8px 11px; border-radius: 9px;
  border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.25));
  background: var(--dsw-alias-bg-base, rgba(15,17,23,0.45));
  color: var(--dsw-alias-label-primary, inherit); font-size: 12.5px; outline: none;
  transition: border-color 140ms ease, box-shadow 140ms ease;
}
.sxj-input:focus {
  border-color: #6366f1; box-shadow: 0 0 0 3px rgba(99,102,241,0.18);
}
.sxj-btn-primary {
  display: inline-flex; align-items: center; justify-content: center; gap: 5px;
  padding: 7px 14px; border-radius: 9px; border: none; flex-shrink: 0;
  background: linear-gradient(135deg, #4f46e5 0%, #6366f1 100%);
  color: #ffffff; font-size: 12px; font-weight: 600; cursor: pointer;
  box-shadow: 0 2px 10px rgba(79,70,229,0.32); transition: opacity 140ms ease, transform 120ms ease;
  white-space: nowrap;
}
.sxj-btn-primary:hover:not(:disabled) { opacity: 0.92; transform: translateY(-0.5px); }
.sxj-btn-primary:disabled { opacity: 0.55; cursor: not-allowed; }
.sxj-btn-ghost {
  display: inline-flex; align-items: center; justify-content: center; gap: 4px;
  padding: 5px 10px; border-radius: 8px; flex-shrink: 0;
  border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.22));
  background: transparent; color: var(--dsw-alias-label-secondary, #94a3b8);
  font-size: 11.5px; font-weight: 500; cursor: pointer; transition: all 140ms ease;
  white-space: nowrap;
}
.sxj-btn-ghost:hover:not(:disabled) {
  background: var(--dsw-alias-interactive-bg-hover, rgba(148,163,184,0.12));
  color: var(--dsw-alias-label-primary, #f8fafc);
  border-color: rgba(99,102,241,0.4);
}
.sxj-chip {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 500;
  border: 1px solid var(--dsw-alias-border-l1, rgba(148,163,184,0.2));
  background: transparent; color: var(--dsw-alias-label-secondary, #94a3b8);
  cursor: pointer; transition: all 130ms ease; white-space: nowrap;
}
.sxj-chip:hover { border-color: rgba(99,102,241,0.45); color: var(--dsw-alias-label-primary, #f8fafc); }
.sxj-chip.active {
  background: rgba(99,102,241,0.18); border-color: rgba(99,102,241,0.55);
  color: var(--dsw-alias-label-primary, #ffffff); font-weight: 600;
}
.sxj-muted { color: var(--dsw-alias-label-secondary, #94a3b8); font-size: 12px; }
.sxj-section-title {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
  font-weight: 600; font-size: 12.5px; margin-bottom: 9px;
}
.sxj-evo-badge {
  display: inline-flex; align-items: center; padding: 1px 6px; border-radius: 999px;
  font-size: 10.5px; font-weight: 600;
  background: linear-gradient(135deg, rgba(245,158,11,0.2), rgba(234,88,12,0.18));
  color: #f59e0b; border: 1px solid rgba(245,158,11,0.35);
}
.sxj-modal-backdrop {
  position: fixed; inset: 0; z-index: 9999; background: rgba(2,6,23,0.62);
  backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center;
  padding: 16px;
}
.sxj-modal {
  width: 100%; max-width: 560px; max-height: 82vh; overflow-y: auto;
  border-radius: 14px; padding: 16px 18px;
  background: var(--dsw-alias-bg-overlay, #141822);
  border: 1px solid var(--dsw-alias-border-l2, rgba(148,163,184,0.26));
  box-shadow: 0 24px 60px rgba(0,0,0,0.45);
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

// Crisp inline SVG icons (zero external icon deps)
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
  return svgIcon(props?.size || 16, [
    h("path", { d: "M12 3a6 6 0 0 0-6 6c0 2.2 1.2 4.1 3 5.2V17a1 1 0 0 0 1 1h4a1 1 0 0 0 1-1v-2.8c1.8-1.1 3-3 3-5.2a6 6 0 0 0-6-6Z" }),
    h("path", { d: "M9.5 21h5" }),
    h("path", { d: "M10 14h4" }),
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

export function SparkleIcon(props: { size?: number }) {
  return svgIcon(props?.size || 14, [
    h("path", { d: "M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z" }),
  ]);
}

export function CheckIcon(props: { size?: number }) {
  return svgIcon(props?.size || 14, [
    h("rect", { x: 3, y: 3, width: 18, height: 18, rx: 4 }),
    h("path", { d: "M8.5 12.2l2.4 2.4 4.8-5.2" }),
  ]);
}

export function SearchIcon(props: { size?: number }) {
  return svgIcon(props?.size || 14, [
    h("circle", { cx: 11, cy: 11, r: 7 }),
    h("path", { d: "m20 20-3.8-3.8" }),
  ]);
}

// Shared reactive store across all panels & views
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
      sxjStore.overviewError = String(e?.message || e || "加载失败");
    } finally {
      sxjStore.overviewLoading = false;
      sxjStore.notify();
    }
  },

  async refreshGraph(memoryType?: string) {
    if (typeof memoryType === "string") sxjStore.graphTypeFilter = memoryType;
    sxjStore.graphLoading = true;
    sxjStore.graphError = "";
    sxjStore.notify();
    try {
      const qs = new URLSearchParams({ limit: "60" });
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
      sxjStore.flywheelError = String(e?.message || e || "飞轮数据加载失败");
    } finally {
      sxjStore.flywheelLoading = false;
      sxjStore.notify();
    }
  },

  async openHistory(memoryId: string, title = "") {
    sxjStore.historyModal = { memoryId, title, loading: true, error: "", versions: [] };
    sxjStore.notify();
    try {
      const resp = await fetch(`/api/suixinji/history?id=${encodeURIComponent(memoryId)}`, {
        credentials: "same-origin",
      });
      const json = await resp.json();
      if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
      if (sxjStore.historyModal?.memoryId === memoryId) {
        sxjStore.historyModal = {
          memoryId,
          title: title || json.versions?.[0]?.title || memoryId,
          loading: false,
          error: "",
          versions: Array.isArray(json.versions) ? json.versions : [],
        };
      }
    } catch (e: any) {
      if (sxjStore.historyModal?.memoryId === memoryId) {
        sxjStore.historyModal = {
          memoryId,
          title,
          loading: false,
          error: String(e?.message || e),
          versions: [],
        };
      }
    } finally {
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
