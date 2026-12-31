/* Page 3: "图谱" — Legible, Non-Overlapping Draggable Infinite Mindmap-Constellation Canvas + History Modal */

import {
  h,
  useState,
  useEffect,
  useMemo,
  useRef,
  TYPE_META,
  sxjStore,
  useSxjStore,
  formatDue,
} from "./theme-and-store";

interface LaidOutNode {
  id: string;
  kind: "core" | "cluster" | "memory" | "more";
  memory_type: string;
  label: string;
  title?: string;
  summary?: string;
  version?: number;
  x: number;
  y: number;
  w: number;
  h: number;
  side: "center" | "left" | "right";
  parentId?: string;
  clusterKey?: string;
  extraCount?: number;
  raw?: any;
}

function buildMindmapLayout(
  rawNodes: any[],
  expandedClusters: Record<string, boolean>,
  onlyEvolved: boolean,
  typeFilter: string,
  searchQuery: string,
  isPortrait: boolean
): { nodes: LaidOutNode[]; edges: Array<{ from: LaidOutNode; to: LaidOutNode; color: string }> } {
  const q = searchQuery.trim().toLowerCase();
  const memories = rawNodes.filter((n) => {
    if (n.kind !== "memory") return false;
    if (onlyEvolved && Number(n.version || 1) < 2) return false;
    if (typeFilter && n.memory_type !== typeFilter) return false;
    if (q) {
      const hay = `${n.title || ""} ${n.label || ""} ${n.summary || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  // Group into the 4 canonical memory domains, sorting evolved (v2+) first and deduplicating exact carbon-copy summaries!
  const byType: Record<string, any[]> = { preference: [], semantic: [], task: [], episodic: [] };
  const seenKeys = new Set<string>();
  for (const m of memories) {
    const k = byType[m.memory_type] ? m.memory_type : "semantic";
    const dedupeKey = `${k}|${String(m.title || "").trim()}|${String(m.summary || "").trim()}`;
    if (seenKeys.has(dedupeKey)) continue;
    seenKeys.add(dedupeKey);
    byType[k].push(m);
  }
  for (const k of Object.keys(byType)) {
    byType[k].sort((a, b) => Number(b.version || 1) - Number(a.version || 1));
  }

  const perClusterCap = typeFilter ? 10 : isPortrait ? 4 : 5;
  const rowGap = isPortrait ? 40 : 44; // Guaranteed vertical spacing — ZERO overlapping labels!
  const cx = isPortrait ? 64 : 620;
  const cy = 360;

  const core: LaidOutNode = {
    id: "__core__",
    kind: "core",
    memory_type: "semantic",
    label: "我",
    x: cx,
    y: cy,
    w: 56,
    h: 56,
    side: "center",
  };

  const laidNodes: LaidOutNode[] = [core];
  const nodeById: Record<string, LaidOutNode> = { __core__: core };
  const edges: Array<{ from: LaidOutNode; to: LaidOutNode; color: string }> = [];

  const placeWing = (types: string[], side: "left" | "right") => {
    const activeTypes = types.filter((t) => byType[t].length > 0);
    if (activeTypes.length === 0) return;

    const clusterBlocks = activeTypes.map((t) => {
      const all = byType[t];
      const cap = expandedClusters[t] ? Math.min(all.length, isPortrait ? 10 : 14) : perClusterCap;
      const shown = all.slice(0, cap);
      const remaining = Math.max(0, all.length - shown.length);
      const rowCount = shown.length + (remaining > 0 ? 1 : 0);
      const blockHeight = Math.max(rowGap, rowCount * rowGap);
      return { type: t, shown, remaining, total: all.length, blockHeight };
    });

    const clusterGap = isPortrait ? 26 : 38;
    const totalHeight =
      clusterBlocks.reduce((acc, b) => acc + b.blockHeight, 0) +
      Math.max(0, clusterBlocks.length - 1) * clusterGap;

    let cursorY = cy - totalHeight / 2;
    const dir = side === "left" ? -1 : 1;
    const hubX = isPortrait ? cx + 132 : cx + dir * 185;
    const leafAnchorX = isPortrait ? cx + 232 : cx + dir * 305;

    for (const blk of clusterBlocks) {
      const meta = TYPE_META[blk.type] || TYPE_META.semantic;
      const hubY = cursorY + blk.blockHeight / 2;
      const hubNode: LaidOutNode = {
        id: `hub:${blk.type}`,
        kind: "cluster",
        memory_type: blk.type,
        label: `${meta.label} (${blk.total})`,
        x: hubX,
        y: hubY,
        w: 116,
        h: 34,
        side,
        parentId: "__core__",
        clusterKey: blk.type,
      };
      laidNodes.push(hubNode);
      nodeById[hubNode.id] = hubNode;
      edges.push({ from: core, to: hubNode, color: meta.color });

      // Detect duplicate titles inside this cluster (e.g. multiple "当前居住城市") and prefer concise summary!
      const titleFreq: Record<string, number> = {};
      for (const m of blk.shown) {
        const t = String(m.title || m.label || "").trim();
        titleFreq[t] = (titleFreq[t] || 0) + 1;
      }

      let itemY = cursorY + rowGap / 2;
      for (const m of blk.shown) {
        const rawTitle = String(m.title || m.label || "").trim();
        const rawSummary = String(m.summary || "").trim().replace(/^(用户|目前|当前)(的)?/, "");
        const displayRaw = titleFreq[rawTitle] > 1 && rawSummary && rawSummary !== rawTitle ? rawSummary : rawTitle || rawSummary;
        const maxChars = isPortrait ? 13 : 14;
        const cleanLabel = displayRaw.length > maxChars ? displayRaw.slice(0, maxChars - 1) + "…" : displayRaw;
        const pillW = Math.min(isPortrait ? 216 : 224, Math.max(126, cleanLabel.length * 13 + (m.version >= 2 ? 52 : 28)));
        const leafX = side === "left" ? leafAnchorX - pillW / 2 : leafAnchorX + pillW / 2;
        const leafNode: LaidOutNode = {
          id: m.id,
          kind: "memory",
          memory_type: blk.type,
          label: cleanLabel,
          title: m.title,
          summary: m.summary,
          version: Number(m.version || 1),
          x: leafX,
          y: itemY,
          w: pillW,
          h: 32,
          side,
          parentId: hubNode.id,
          raw: m,
        };
        laidNodes.push(leafNode);
        nodeById[leafNode.id] = leafNode;
        edges.push({ from: hubNode, to: leafNode, color: meta.color });
        itemY += rowGap;
      }

      if (blk.remaining > 0) {
        const moreW = 116;
        const moreNode: LaidOutNode = {
          id: `more:${blk.type}`,
          kind: "more",
          memory_type: blk.type,
          label: `+${blk.remaining} 展开更多`,
          x: side === "left" ? leafAnchorX - moreW / 2 : leafAnchorX + moreW / 2,
          y: itemY,
          w: moreW,
          h: 28,
          side,
          parentId: hubNode.id,
          clusterKey: blk.type,
          extraCount: blk.remaining,
        };
        laidNodes.push(moreNode);
        edges.push({ from: hubNode, to: moreNode, color: meta.color });
      }

      cursorY += blk.blockHeight + clusterGap;
    }
  };

  if (isPortrait) {
    // Portrait narrow sidebar: compact single-side tree uses tall vertical space -> ~2x larger legible Chinese text!
    placeWing(["preference", "semantic", "task", "episodic"], "right");
  } else {
    placeWing(["preference", "semantic"], "left");
    placeWing(["task", "episodic"], "right");
  }

  return { nodes: laidNodes, edges };
}

export function MemoryHistoryModal() {
  const store = useSxjStore();
  const modal = store.historyModal;
  if (!modal) return null;

  return h(
    "div",
    {
      className: "sxj-modal-backdrop",
      onClick: (e: any) => {
        if (e.target === e.currentTarget) sxjStore.closeHistory();
      },
    },
    h(
      "div",
      { className: "sxj-modal" },
      h(
        "div",
        { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "14px" } },
        h(
          "div",
          null,
          h("div", { style: { fontWeight: 600, fontSize: "15.5px" } }, modal.title || "记忆演化历史"),
          h("div", { style: { fontSize: "12px", color: "var(--sxj-text-3)" } }, `共 ${modal.versions.length} 个版本`)
        ),
        h("button", { className: "sxj-btn-ghost", onClick: () => sxjStore.closeHistory() }, "关闭")
      ),
      modal.loading
        ? h("div", { style: { color: "var(--sxj-text-3)", padding: "20px 0", textAlign: "center" } }, "加载演化版本中…")
        : modal.error
          ? h("div", { style: { color: "#e85d6b", fontSize: "13px" } }, modal.error)
          : h(
              "div",
              { style: { display: "flex", flexDirection: "column", gap: "10px" } },
              ...modal.versions.map((v: any, idx: number) => {
                const isLatest = idx === modal.versions.length - 1;
                const quotes: string[] = Array.isArray(v.evidence_quotes)
                  ? v.evidence_quotes
                  : Array.isArray(v.evidences)
                    ? v.evidences.map((ev: any) => ev?.quote || ev?.content || "").filter(Boolean)
                    : [];
                return h(
                  "div",
                  {
                    key: v.version ?? idx,
                    style: {
                      borderRadius: "10px",
                      padding: "12px 14px",
                      background: isLatest ? "rgba(229,160,55,0.09)" : "rgba(255,255,255,0.03)",
                      border: isLatest ? "1px solid rgba(229,160,55,0.34)" : "1px solid var(--sxj-hairline)",
                    },
                  },
                  h(
                    "div",
                    { style: { display: "flex", justifyContent: "space-between", marginBottom: "5px", fontSize: "12px" } },
                    h("span", { style: { fontWeight: 600, color: isLatest ? "#e5a037" : "var(--sxj-text-3)" } }, `v${v.version ?? idx + 1}${isLatest ? " · 当前生效" : ""}`),
                    h("span", { className: "sxj-num", style: { fontSize: "11px", color: "var(--sxj-text-3)" } }, formatDue(v.updated_at || v.created_at || v.event_time || ""))
                  ),
                  h("div", { style: { fontSize: "14px", fontWeight: 500, lineHeight: 1.55 } }, v.summary || v.content || v.title || ""),
                  quotes.length > 0
                    ? h(
                        "div",
                        { style: { marginTop: "6px", paddingTop: "6px", borderTop: "1px dashed var(--sxj-hairline)", fontSize: "12px", color: "var(--sxj-text-3)" } },
                        `原文：「${quotes[0]}」`
                      )
                    : null
                );
              })
            )
    )
  );
}

export function MemoryGraphView(props: { width: number }) {
  const store = useSxjStore();
  const isDesktop = props.width >= 760;
  const [onlyEvolved, setOnlyEvolved] = useState(false);
  const [searchQ, setSearchQ] = useState("");
  const [expandedClusters, setExpandedClusters] = useState({} as Record<string, boolean>);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [hoveredId, setHoveredId] = useState("");
  const [selectedNode, setSelectedNode] = useState(null as LaidOutNode | null);
  const dragOrigin = useRef({ x: 0, y: 0, px: 0, py: 0 });

  useEffect(() => {
    if (!store.graph && !store.graphLoading) {
      void sxjStore.refreshGraph();
    }
  }, []);

  const isPortrait = !isDesktop;
  const layout = useMemo(
    () =>
      buildMindmapLayout(
        store.graph?.nodes || [],
        expandedClusters,
        onlyEvolved,
        store.graphTypeFilter || "",
        searchQ,
        isPortrait
      ),
    [store.graph, expandedClusters, onlyEvolved, store.graphTypeFilter, searchQ, isPortrait]
  );

  // Compute tight auto-fit viewBox with explicit top clearance for the floating filter HUD!
  const bounds = useMemo(() => {
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const n of layout.nodes) {
      minX = Math.min(minX, n.x - n.w / 2);
      maxX = Math.max(maxX, n.x + n.w / 2);
      minY = Math.min(minY, n.y - n.h / 2);
      maxY = Math.max(maxY, n.y + n.h / 2);
    }
    if (!Number.isFinite(minX)) {
      return { x: 0, y: 0, w: 600, h: 600, cx: 300, cy: 300 };
    }
    const padX = isPortrait ? 20 : 38;
    const padTop = isPortrait ? 66 : 74;
    const padBottom = isPortrait ? 58 : 42;
    const bx = minX - padX;
    const by = minY - padTop;
    const bw = maxX - minX + padX * 2;
    const bh = maxY - minY + padTop + padBottom;
    return { x: bx, y: by, w: bw, h: bh, cx: bx + bw / 2, cy: by + bh / 2 };
  }, [layout.nodes, isPortrait]);

  const activeFocusId = hoveredId || selectedNode?.id || "";
  const activePathIds = useMemo(() => {
    if (!activeFocusId) return null;
    const set = new Set<string>([activeFocusId, "__core__"]);
    const focused = layout.nodes.find((n) => n.id === activeFocusId);
    if (focused?.parentId) set.add(focused.parentId);
    for (const e of layout.edges) {
      if (e.from.id === activeFocusId) set.add(e.to.id);
      if (e.to.id === activeFocusId) set.add(e.from.id);
    }
    return set;
  }, [activeFocusId, layout]);

  const onPointerDown = (e: any) => {
    if (e.target?.closest?.("[data-sxj-interactive='1']")) return;
    setDragging(true);
    dragOrigin.current = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y };
  };
  const onPointerMove = (e: any) => {
    if (!dragging) return;
    setPan({
      x: dragOrigin.current.px + (e.clientX - dragOrigin.current.x),
      y: dragOrigin.current.py + (e.clientY - dragOrigin.current.y),
    });
  };
  const onPointerUp = () => setDragging(false);
  const onWheel = (e: any) => {
    e.preventDefault();
    const delta = e.deltaY < 0 ? 0.12 : -0.12;
    setZoom((z: number) => Math.max(0.55, Math.min(2.2, +(z + delta).toFixed(2))));
  };
  const resetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const selectedHistory = selectedNode ? store.historyCache[selectedNode.id] : null;

  return h(
    "div",
    {
      className: "sxj-dot-grid",
      onPointerDown,
      onPointerMove,
      onPointerUp,
      onPointerLeave: onPointerUp,
      onWheel,
      style: {
        position: "relative",
        flex: 1,
        width: "100%",
        height: "100%",
        minHeight: "460px",
        overflow: "hidden",
        cursor: dragging ? "grabbing" : "grab",
        userSelect: "none",
      },
    },
    // Top-left floating filter + search HUD
    h(
      "div",
      {
        "data-sxj-interactive": "1",
        className: "sxj-hud-pill",
        style: { position: "absolute", top: "14px", left: "14px", zIndex: 10, flexWrap: "wrap", maxWidth: "calc(100% - 28px)" },
      },
      ...[
        { k: "", l: "全部" },
        { k: "preference", l: "偏好" },
        { k: "task", l: "待办" },
        { k: "semantic", l: "事实" },
        { k: "episodic", l: "经历" },
      ].map((f) => {
        const act = (store.graphTypeFilter || "") === f.k;
        return h(
          "button",
          {
            key: f.k || "all",
            onClick: () => {
              setSelectedNode(null);
              resetView();
              void sxjStore.refreshGraph(f.k);
            },
            style: {
              border: "none",
              background: act ? "rgba(110,123,242,0.26)" : "transparent",
              color: act ? "#ffffff" : "var(--sxj-text-2)",
              padding: "4px 9px",
              borderRadius: "7px",
              fontSize: "12.5px",
              fontWeight: act ? 600 : 400,
              cursor: "pointer",
            },
          },
          f.l
        );
      }),
      h("span", { style: { width: "1px", height: "14px", background: "var(--sxj-hairline-strong)", margin: "0 2px" } }),
      h(
        "button",
        {
          onClick: () => setOnlyEvolved((v: boolean) => !v),
          style: {
            border: "none",
            background: onlyEvolved ? "rgba(229,160,55,0.22)" : "transparent",
            color: onlyEvolved ? "#e5a037" : "var(--sxj-text-2)",
            padding: "4px 9px",
            borderRadius: "7px",
            fontSize: "12.5px",
            fontWeight: onlyEvolved ? 600 : 400,
            cursor: "pointer",
          },
        },
        onlyEvolved ? "● 仅演化" : "仅演化"
      ),
      isDesktop
        ? h("input", {
            value: searchQ,
            onChange: (e: any) => setSearchQ(e.target.value),
            placeholder: "定位节点…",
            style: {
              width: "110px",
              padding: "3px 8px",
              marginLeft: "4px",
              borderRadius: "6px",
              border: "1px solid var(--sxj-hairline)",
              background: "rgba(255,255,255,0.04)",
              color: "var(--sxj-text-1)",
              fontSize: "12px",
              outline: "none",
            },
          })
        : null
    ),

    // Bottom-right zoom & recenter HUD
    h(
      "div",
      {
        "data-sxj-interactive": "1",
        className: "sxj-hud-pill",
        style: { position: "absolute", right: "14px", bottom: "14px", zIndex: 10 },
      },
      h("button", { className: "sxj-micro-btn", onClick: () => setZoom((z: number) => Math.max(0.55, +(z - 0.15).toFixed(2))) }, "−"),
      h("span", { className: "sxj-num", style: { fontSize: "12px", minWidth: "42px", textAlign: "center", color: "var(--sxj-text-2)" } }, `${Math.round(zoom * 100)}%`),
      h("button", { className: "sxj-micro-btn", onClick: () => setZoom((z: number) => Math.min(2.2, +(z + 0.15).toFixed(2))) }, "+"),
      h("span", { style: { width: "1px", height: "14px", background: "var(--sxj-hairline-strong)", margin: "0 2px" } }),
      h("button", { className: "sxj-micro-btn", onClick: resetView }, "居中")
    ),

    // Selected Node Glass Detail Card
    selectedNode
      ? h(
          "div",
          {
            "data-sxj-interactive": "1",
            className: "sxj-hud-pill",
            style: {
              position: "absolute",
              top: "14px",
              right: "14px",
              zIndex: 12,
              width: isDesktop ? "288px" : "240px",
              flexDirection: "column",
              alignItems: "stretch",
              padding: "14px 16px",
              gap: "8px",
            },
          },
          h(
            "div",
            { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" } },
            h("span", { style: { fontWeight: 600, fontSize: "14px" } }, selectedNode.title || selectedNode.label),
            h("button", { className: "sxj-micro-btn", onClick: () => setSelectedNode(null) }, "×")
          ),
          h("div", { style: { fontSize: "13px", color: "var(--sxj-text-2)", lineHeight: 1.55 } }, selectedNode.summary),
          selectedHistory?.versions?.length > 1
            ? h(
                "div",
                { className: "sxj-num", style: { fontSize: "12px", color: "#e5a037", fontWeight: 600 } },
                `已演化 ${selectedHistory.versions.length} 个版本（${selectedHistory.versions.map((v: any, i: number) => `v${v.version ?? i + 1}`).join(" → ")}）`
              )
            : null,
          h(
            "button",
            {
              className: "sxj-btn-ghost",
              style: { width: "100%", marginTop: "2px" },
              onClick: () => void sxjStore.openHistory(selectedNode.id, selectedNode.title),
            },
            "查看完整演化详情 →"
          )
        )
      : null,

    // Infinite Full-Bleed Mindmap SVG Canvas
    h(
      "svg",
      {
        width: "100%",
        height: "100%",
        viewBox: `${bounds.x} ${bounds.y} ${bounds.w} ${bounds.h}`,
        preserveAspectRatio: "xMidYMid meet",
        style: { display: "block", width: "100%", height: "100%" },
      },
      h(
        "defs",
        null,
        h(
          "radialGradient",
          { id: "sxjCoreGradV5", cx: "50%", cy: "50%", r: "50%" },
          h("stop", { offset: "0%", stopColor: "#7c88f7" }),
          h("stop", { offset: "100%", stopColor: "#4f5be5" })
        )
      ),
      h(
        "g",
        {
          transform: `translate(${bounds.cx + pan.x}, ${bounds.cy + pan.y}) scale(${zoom}) translate(${-bounds.cx}, ${-bounds.cy})`,
        },
        // Smooth horizontal S-curve Bezier links
        ...layout.edges.map((e, idx) => {
          const sx = e.from.side === "center" ? e.from.x : e.from.x + (e.to.side === "left" ? -e.from.w / 2 : e.from.w / 2);
          const tx = e.to.x + (e.to.side === "left" ? e.to.w / 2 : -e.to.w / 2);
          const cpx = (sx + tx) / 2;
          const hi = !activePathIds || (activePathIds.has(e.from.id) && activePathIds.has(e.to.id));
          return h("path", {
            key: `ed-${idx}`,
            d: `M${sx},${e.from.y} C${cpx},${e.from.y} ${cpx},${e.to.y} ${tx},${e.to.y}`,
            fill: "none",
            stroke: e.color,
            strokeOpacity: hi ? 0.45 : 0.1,
            strokeWidth: hi && activePathIds ? 2.2 : 1.4,
          });
        }),

        // Render Nodes (Core + Cluster Hubs + Crisp Readable Named Memory Pill Cards!)
        ...layout.nodes.map((n) => {
          const meta = TYPE_META[n.memory_type] || TYPE_META.semantic;
          const dimmed = activePathIds && !activePathIds.has(n.id);

          if (n.kind === "core") {
            return h(
              "g",
              { key: n.id },
              h("circle", { cx: n.x, cy: n.y, r: 36, fill: "rgba(110,123,242,0.14)" }),
              h("circle", { cx: n.x, cy: n.y, r: 25, fill: "url(#sxjCoreGradV5)", stroke: "#c7d2fe", strokeWidth: 1.6 }),
              h("text", { x: n.x, y: n.y + 5, textAnchor: "middle", fill: "#ffffff", fontSize: 15, fontWeight: 700 }, "我")
            );
          }

          if (n.kind === "cluster") {
            return h(
              "g",
              {
                key: n.id,
                "data-sxj-interactive": "1",
                style: { cursor: "pointer", opacity: dimmed ? 0.25 : 1 },
                onMouseEnter: () => setHoveredId(n.id),
                onMouseLeave: () => setHoveredId(""),
                onClick: () => {
                  if (n.clusterKey) {
                    setExpandedClusters((prev: Record<string, boolean>) => ({
                      ...prev,
                      [n.clusterKey!]: !prev[n.clusterKey!],
                    }));
                  }
                },
              },
              h("rect", {
                x: n.x - n.w / 2,
                y: n.y - n.h / 2,
                width: n.w,
                height: n.h,
                rx: 10,
                fill: meta.bg,
                stroke: meta.border,
                strokeWidth: 1.4,
              }),
              h(
                "text",
                { x: n.x, y: n.y + 4.5, textAnchor: "middle", fill: meta.color, fontSize: 12.5, fontWeight: 700 },
                n.label
              )
            );
          }

          if (n.kind === "more") {
            return h(
              "g",
              {
                key: n.id,
                "data-sxj-interactive": "1",
                style: { cursor: "pointer", opacity: dimmed ? 0.25 : 0.9 },
                onClick: () => {
                  if (n.clusterKey) {
                    setExpandedClusters((prev: Record<string, boolean>) => ({ ...prev, [n.clusterKey!]: true }));
                  }
                },
              },
              h("rect", {
                x: n.x - n.w / 2,
                y: n.y - n.h / 2,
                width: n.w,
                height: n.h,
                rx: 14,
                fill: "rgba(255,255,255,0.04)",
                stroke: "rgba(255,255,255,0.16)",
                strokeDasharray: "3 3",
              }),
              h("text", { x: n.x, y: n.y + 4, textAnchor: "middle", fill: "#9aa2b1", fontSize: 11.5 }, n.label)
            );
          }

          // Memory Leaf Node — Calm Obsidian/Linear Glass Pill + Restrained Golden v2+ Tag!
          const ver = Number(n.version || 1);
          const isEvo = ver >= 2;
          const isFocused = hoveredId === n.id || selectedNode?.id === n.id;
          return h(
            "g",
            {
              key: n.id,
              "data-sxj-interactive": "1",
              style: { cursor: "pointer", opacity: dimmed ? 0.2 : 1 },
              onMouseEnter: () => setHoveredId(n.id),
              onMouseLeave: () => setHoveredId(""),
              onClick: (ev: any) => {
                ev.stopPropagation();
                setSelectedNode(n);
                void sxjStore.fetchHistoryInline(n.id);
              },
            },
            h("rect", {
              x: n.x - n.w / 2,
              y: n.y - n.h / 2,
              width: n.w,
              height: n.h,
              rx: 9,
              fill: isFocused ? "#222836" : "#151922",
              stroke: isFocused ? "#ffffff" : ver >= 3 ? "rgba(229,160,55,0.52)" : "rgba(255,255,255,0.13)",
              strokeWidth: isFocused ? 1.8 : ver >= 3 ? 1.3 : 1,
            }),
            // Colored leading dot inside pill
            h("circle", { cx: n.x - n.w / 2 + 12, cy: n.y, r: 3.5, fill: meta.color }),
            // Legible Chinese title
            h(
              "text",
              {
                x: n.x - n.w / 2 + 22,
                y: n.y + 4.5,
                textAnchor: "start",
                fill: isFocused ? "#ffffff" : "#e5e7eb",
                fontSize: 12.5,
                fontWeight: isFocused ? 600 : 400,
              },
              n.label
            ),
            // Compact golden v2+ pill badge on right of card
            isEvo
              ? h(
                  "g",
                  null,
                  h("rect", {
                    x: n.x + n.w / 2 - 31,
                    y: n.y - 9,
                    width: 24,
                    height: 18,
                    rx: 6,
                    fill: ver >= 3 ? "rgba(229,160,55,0.22)" : "rgba(229,160,55,0.13)",
                  }),
                  h(
                    "text",
                    {
                      x: n.x + n.w / 2 - 19,
                      y: n.y + 3.5,
                      textAnchor: "middle",
                      fill: "#f0b44c",
                      fontSize: 10.5,
                      fontWeight: 700,
                    },
                    `v${ver}`
                  )
                )
              : null
          );
        })
      )
    )
  );
}
