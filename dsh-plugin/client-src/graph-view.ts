/* Page 3: "图谱" — Full-Bleed Draggable & Zoomable Infinite Memory Constellation Canvas + History Modal */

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

interface Pos {
  x: number;
  y: number;
}

function computeOrganicLayout(nodes: any[], edges: any[]): Record<string, Pos> {
  const pos: Record<string, Pos> = {};
  const cx = 560;
  const cy = 340;
  pos["__core__"] = { x: cx, y: cy };

  const clusters = nodes.filter((n) => n.kind === "cluster");
  const memories = nodes.filter((n) => n.kind === "memory");

  const clusterAngles: Record<string, number> = {
    "cluster:preference": -Math.PI * 0.72,
    "cluster:task": -Math.PI * 0.28,
    "cluster:semantic": Math.PI * 0.72,
    "cluster:episodic": Math.PI * 0.28,
  };

  clusters.forEach((c, idx) => {
    const angle =
      clusterAngles[c.id] !== undefined
        ? clusterAngles[c.id]
        : (idx / Math.max(clusters.length, 1)) * Math.PI * 2 - Math.PI / 2;
    clusterAngles[c.id] = angle;
    pos[c.id] = {
      x: cx + Math.cos(angle) * 165,
      y: cy + Math.sin(angle) * 135,
    };
  });

  const memToCluster: Record<string, string> = {};
  for (const e of edges) {
    if (e.kind === "belongs_to") memToCluster[e.target] = e.source;
  }

  const byCluster: Record<string, any[]> = {};
  for (const m of memories) {
    const cid = memToCluster[m.id] || clusters[0]?.id || "__core__";
    if (!byCluster[cid]) byCluster[cid] = [];
    byCluster[cid].push(m);
  }

  Object.entries(byCluster).forEach(([cid, list]) => {
    const baseAngle = clusterAngles[cid] ?? 0;
    const spread = Math.min(Math.PI * 0.42, 0.2 * Math.max(list.length, 2));
    list.forEach((m, i) => {
      const ring = i % 3;
      const frac = list.length === 1 ? 0.5 : i / (list.length - 1);
      const angle = baseAngle - spread / 2 + frac * spread;
      const rx = 215 + ring * 56;
      const ry = 148 + ring * 42;
      pos[m.id] = {
        x: cx + Math.cos(angle) * rx,
        y: cy + Math.sin(angle) * ry,
      };
    });
  });

  return pos;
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
        { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "12px" } },
        h(
          "div",
          null,
          h("div", { style: { fontWeight: 700, fontSize: "14.5px" } }, modal.title || "记忆演化历史"),
          h("div", { className: "sxj-muted", style: { fontSize: "11.5px" } }, `共 ${modal.versions.length} 个版本`)
        ),
        h("button", { className: "sxj-btn-ghost", onClick: () => sxjStore.closeHistory() }, "关闭")
      ),
      modal.loading
        ? h("div", { className: "sxj-muted", style: { padding: "20px 0", textAlign: "center" } }, "加载演化版本中…")
        : modal.error
          ? h("div", { style: { color: "#f43f5e", fontSize: "12.5px" } }, modal.error)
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
                      padding: "11px 13px",
                      background: isLatest ? "rgba(99,102,241,0.11)" : "rgba(148,163,184,0.06)",
                      border: isLatest ? "1px solid rgba(99,102,241,0.44)" : "1px solid rgba(148,163,184,0.16)",
                    },
                  },
                  h(
                    "div",
                    { style: { display: "flex", justifyContent: "space-between", marginBottom: "5px", fontSize: "11.5px" } },
                    h("span", { style: { fontWeight: 700, color: isLatest ? "#f59e0b" : "#94a3b8" } }, `v${v.version ?? idx + 1}${isLatest ? " · 当前生效" : ""}`),
                    h("span", { className: "sxj-muted", style: { fontSize: "11px" } }, formatDue(v.updated_at || v.created_at || v.event_time || ""))
                  ),
                  h("div", { style: { fontSize: "13px", fontWeight: 500 } }, v.summary || v.content || v.title || ""),
                  quotes.length > 0
                    ? h(
                        "div",
                        { style: { marginTop: "6px", paddingTop: "6px", borderTop: "1px dashed rgba(148,163,184,0.2)" } },
                        ...quotes.slice(0, 3).map((q, qi) =>
                          h("div", { key: qi, className: "sxj-muted", style: { fontSize: "11.5px" } }, `「${q}」`)
                        )
                      )
                    : null
                );
              })
            )
    )
  );
}

export function MemoryGraphView() {
  const store = useSxjStore();
  const [onlyEvolved, setOnlyEvolved] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const [hoveredId, setHoveredId] = useState("");
  const [selectedNode, setSelectedNode] = useState(null as any);
  const dragOrigin = useRef({ x: 0, y: 0, px: 0, py: 0 });

  useEffect(() => {
    if (!store.graph && !store.graphLoading) {
      void sxjStore.refreshGraph();
    }
  }, []);

  const g = store.graph;
  const visible = useMemo(() => {
    const rawNodes: any[] = g?.nodes || [];
    const rawEdges: any[] = g?.edges || [];
    const keepMem = new Set(
      rawNodes
        .filter((n) => n.kind === "memory" && (!onlyEvolved || Number(n.version || 1) >= 2))
        .map((n) => n.id)
    );
    const keepEdges = rawEdges.filter((e) => e.kind === "belongs_to" && keepMem.has(e.target));
    const keepIds = new Set<string>([...keepMem]);
    for (const e of keepEdges) keepIds.add(e.source);
    return {
      nodes: rawNodes.filter((n) => keepIds.has(n.id)),
      edges: keepEdges,
    };
  }, [g, onlyEvolved]);

  const pos = useMemo(() => computeOrganicLayout(visible.nodes, visible.edges), [visible]);

  const connected = useMemo(() => {
    const focus = hoveredId || selectedNode?.id || "";
    if (!focus) return null;
    const set = new Set<string>([focus]);
    for (const e of visible.edges) {
      if (e.source === focus) set.add(e.target);
      if (e.target === focus) set.add(e.source);
    }
    return set;
  }, [hoveredId, selectedNode, visible.edges]);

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
    setZoom((z: number) => Math.max(0.5, Math.min(2.4, +(z + delta).toFixed(2))));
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
    // Top-left floating filter HUD pill
    h(
      "div",
      {
        "data-sxj-interactive": "1",
        className: "sxj-hud-pill",
        style: { position: "absolute", top: "14px", left: "14px", zIndex: 10, flexWrap: "wrap" },
      },
      ...[
        { k: "", l: "全部" },
        { k: "preference", l: "偏好" },
        { k: "task", l: "待办" },
        { k: "semantic", l: "事实" },
        { k: "episodic", l: "经历" },
      ].map((f) =>
        h(
          "button",
          {
            key: f.k || "all",
            onClick: () => {
              setSelectedNode(null);
              void sxjStore.refreshGraph(f.k);
            },
            style: {
              border: "none",
              background: store.graphTypeFilter === f.k ? "rgba(99,102,241,0.28)" : "transparent",
              color: store.graphTypeFilter === f.k ? "#ffffff" : "#94a3b8",
              padding: "3px 8px",
              borderRadius: "6px",
              fontSize: "12px",
              fontWeight: store.graphTypeFilter === f.k ? 600 : 400,
              cursor: "pointer",
            },
          },
          f.l
        )
      ),
      h("span", { style: { width: "1px", height: "14px", background: "rgba(148,163,184,0.22)" } }),
      h(
        "button",
        {
          onClick: () => setOnlyEvolved((v: boolean) => !v),
          style: {
            border: "none",
            background: onlyEvolved ? "rgba(245,158,11,0.24)" : "transparent",
            color: onlyEvolved ? "#f59e0b" : "#94a3b8",
            padding: "3px 8px",
            borderRadius: "6px",
            fontSize: "12px",
            fontWeight: onlyEvolved ? 600 : 400,
            cursor: "pointer",
          },
        },
        onlyEvolved ? "● 仅演化" : "仅演化"
      )
    ),

    // Bottom-right floating zoom & center HUD pill
    h(
      "div",
      {
        "data-sxj-interactive": "1",
        className: "sxj-hud-pill",
        style: { position: "absolute", right: "14px", bottom: "14px", zIndex: 10 },
      },
      h("button", { className: "sxj-micro-btn", onClick: () => setZoom((z: number) => Math.max(0.5, +(z - 0.15).toFixed(2))) }, "−"),
      h("span", { style: { fontSize: "12px", minWidth: "42px", textAlign: "center", color: "#cbd5e1" } }, `${Math.round(zoom * 100)}%`),
      h("button", { className: "sxj-micro-btn", onClick: () => setZoom((z: number) => Math.min(2.4, +(z + 0.15).toFixed(2))) }, "+"),
      h("span", { style: { width: "1px", height: "14px", background: "rgba(148,163,184,0.22)" } }),
      h("button", { className: "sxj-micro-btn", onClick: resetView }, "居中")
    ),

    // Selected Node Floating Glass Popover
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
              width: "268px",
              flexDirection: "column",
              alignItems: "stretch",
              padding: "12px 14px",
              gap: "8px",
            },
          },
          h(
            "div",
            { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "6px" } },
            h("span", { style: { fontWeight: 700, fontSize: "13px" } }, selectedNode.title || selectedNode.label),
            h("button", { className: "sxj-micro-btn", onClick: () => setSelectedNode(null) }, "×")
          ),
          h("div", { className: "sxj-muted", style: { fontSize: "12px", lineHeight: 1.45 } }, selectedNode.summary),
          selectedHistory?.versions?.length > 1
            ? h(
                "div",
                { style: { fontSize: "11.5px", color: "#f59e0b" } },
                selectedHistory.versions.map((v: any, i: number) => `v${v.version ?? i + 1}`).join(" → ")
              )
            : null,
          h(
            "button",
            {
              className: "sxj-btn-ghost",
              style: { width: "100%", marginTop: "2px" },
              onClick: () => void sxjStore.openHistory(selectedNode.id, selectedNode.title),
            },
            "查看完整演化 →"
          )
        )
      : null,

    // Infinite Full-Bleed SVG Canvas
    h(
      "svg",
      {
        width: "100%",
        height: "100%",
        viewBox: "0 0 1120 680",
        preserveAspectRatio: "xMidYMid meet",
        style: { display: "block", width: "100%", height: "100%" },
      },
      h(
        "defs",
        null,
        h(
          "radialGradient",
          { id: "sxjCenterCore", cx: "50%", cy: "50%", r: "50%" },
          h("stop", { offset: "0%", stopColor: "#818cf8" }),
          h("stop", { offset: "100%", stopColor: "#4f46e5" })
        ),
        h(
          "filter",
          { id: "sxjGlow", x: "-40%", y: "-40%", width: "180%", height: "180%" },
          h("feGaussianBlur", { stdDeviation: "4", result: "blur" }),
          h("feMerge", null, h("feMergeNode", { in: "blur" }), h("feMergeNode", { in: "SourceGraphic" }))
        )
      ),
      h(
        "g",
        {
          transform: `translate(${560 + pan.x}, ${340 + pan.y}) scale(${zoom}) translate(-560, -340)`,
        },
        // Curved spokes: Core -> Cluster
        ...visible.nodes
          .filter((n) => n.kind === "cluster")
          .map((c) => {
            const p = pos[c.id];
            if (!p) return null;
            const meta = TYPE_META[c.memory_type] || TYPE_META.semantic;
            const mx = (560 + p.x) / 2;
            const my = (340 + p.y) / 2 - 18;
            return h("path", {
              key: `spoke-${c.id}`,
              d: `M560,340 Q${mx},${my} ${p.x},${p.y}`,
              fill: "none",
              stroke: meta.color,
              strokeOpacity: 0.35,
              strokeWidth: 1.8,
            });
          }),
        // Curved edges: Cluster -> Memory
        ...visible.edges.map((e, i) => {
          const s = pos[e.source];
          const t = pos[e.target];
          if (!s || !t) return null;
          const memNode = visible.nodes.find((n) => n.id === e.target);
          const meta = TYPE_META[memNode?.memory_type] || TYPE_META.semantic;
          const hi = !connected || (connected.has(e.source) && connected.has(e.target));
          const mx = (s.x + t.x) / 2;
          const my = (s.y + t.y) / 2 + 12;
          return h("path", {
            key: `edge-${i}`,
            d: `M${s.x},${s.y} Q${mx},${my} ${t.x},${t.y}`,
            fill: "none",
            stroke: meta.color,
            strokeOpacity: hi ? 0.38 : 0.08,
            strokeWidth: hi && connected ? 2 : 1.1,
          });
        }),
        // Central Hub "我"
        h(
          "g",
          { filter: "url(#sxjGlow)" },
          h("circle", { cx: 560, cy: 340, r: 34, fill: "rgba(99,102,241,0.16)" }),
          h("circle", { cx: 560, cy: 340, r: 23, fill: "url(#sxjCenterCore)", stroke: "#c7d2fe", strokeWidth: 1.8 }),
          h("text", { x: 560, y: 345, textAnchor: "middle", fill: "#ffffff", fontSize: 13.5, fontWeight: 700 }, "我")
        ),
        // Cluster & Memory Nodes
        ...visible.nodes.map((n) => {
          const p = pos[n.id];
          if (!p) return null;
          const meta = TYPE_META[n.memory_type] || TYPE_META.semantic;
          const isEvo = n.kind === "memory" && Number(n.version || 1) >= 2;
          const dimmed = connected && !connected.has(n.id);
          const isFocused = hoveredId === n.id || selectedNode?.id === n.id;
          const r = n.kind === "cluster" ? 16 : isEvo ? 11 : 7.5;

          return h(
            "g",
            {
              key: n.id,
              "data-sxj-interactive": n.kind === "memory" ? "1" : undefined,
              style: { cursor: n.kind === "memory" ? "pointer" : "default", opacity: dimmed ? 0.16 : 1 },
              onMouseEnter: () => setHoveredId(n.id),
              onMouseLeave: () => setHoveredId(""),
              onClick: (ev: any) => {
                if (n.kind !== "memory") return;
                ev.stopPropagation();
                setSelectedNode(n);
                void sxjStore.fetchHistoryInline(n.id);
              },
            },
            isEvo
              ? h("circle", {
                  cx: p.x,
                  cy: p.y,
                  r: r + 4.5,
                  fill: "none",
                  stroke: "#f59e0b",
                  strokeWidth: 1.8,
                  strokeDasharray: "3 2.5",
                })
              : null,
            h("circle", {
              cx: p.x,
              cy: p.y,
              r,
              fill: n.kind === "cluster" ? meta.bg : meta.color,
              stroke: isFocused ? "#ffffff" : n.kind === "cluster" ? meta.color : "#0b0e14",
              strokeWidth: isFocused ? 2.2 : 1.5,
            }),
            n.kind === "cluster" || isFocused
              ? h(
                  "text",
                  {
                    x: p.x,
                    y: p.y + (n.kind === "cluster" ? -24 : -17),
                    textAnchor: "middle",
                    fill: n.kind === "cluster" ? meta.color : "#f8fafc",
                    fontSize: n.kind === "cluster" ? 12.5 : 11,
                    fontWeight: 700,
                    style: { paintOrder: "stroke", stroke: "#0b0e14", strokeWidth: 3.5 },
                  },
                  String(n.label || "").slice(0, 14)
                )
              : null
          );
        })
      )
    )
  );
}
