/* Interactive SVG Memory Constellation Graph + Bi-Temporal Evolution Timeline + History Modal */

import {
  h,
  useState,
  useEffect,
  useMemo,
  TYPE_META,
  sxjStore,
  useSxjStore,
  formatDue,
} from "./theme-and-store";

interface Pos {
  x: number;
  y: number;
}

function computeConstellationLayout(
  nodes: any[],
  edges: any[],
  width: number,
  height: number
): Record<string, Pos> {
  const pos: Record<string, Pos> = {};
  const cx = width / 2;
  const cy = height / 2;
  pos["__core__"] = { x: cx, y: cy };

  const clusters = nodes.filter((n) => n.kind === "cluster");
  const memories = nodes.filter((n) => n.kind === "memory");
  const notes = nodes.filter((n) => n.kind === "note");

  // Place clusters evenly around center
  const clusterRadius = Math.min(width, height) * 0.21;
  const clusterAngle: Record<string, number> = {};
  clusters.forEach((c, idx) => {
    const angle = (idx / Math.max(clusters.length, 1)) * Math.PI * 2 - Math.PI / 2;
    clusterAngle[c.id] = angle;
    pos[c.id] = {
      x: cx + Math.cos(angle) * clusterRadius,
      y: cy + Math.sin(angle) * clusterRadius,
    };
  });

  // Group memories by parent cluster
  const memToCluster: Record<string, string> = {};
  for (const e of edges) {
    if (e.kind === "belongs_to") {
      memToCluster[e.target] = e.source;
    }
  }
  const byCluster: Record<string, any[]> = {};
  for (const m of memories) {
    const cid = memToCluster[m.id] || clusters[0]?.id || "__core__";
    if (!byCluster[cid]) byCluster[cid] = [];
    byCluster[cid].push(m);
  }

  // Place memories in dual concentric arcs around their cluster sector
  const sectorSpan = (Math.PI * 2) / Math.max(clusters.length, 1);
  Object.entries(byCluster).forEach(([cid, list]) => {
    const baseAngle = clusterAngle[cid] ?? 0;
    const spread = Math.min(sectorSpan * 0.84, Math.PI * 1.1);
    list.forEach((m, i) => {
      const ring = i % 2;
      const frac = list.length === 1 ? 0.5 : i / (list.length - 1);
      const angle = baseAngle - spread / 2 + frac * spread;
      const r = Math.min(width, height) * (ring === 0 ? 0.36 : 0.44);
      pos[m.id] = {
        x: cx + Math.cos(angle) * r,
        y: cy + Math.sin(angle) * r,
      };
    });
  });

  // Place note satellites slightly outside their linked memory
  const noteToMem: Record<string, string> = {};
  for (const e of edges) {
    if (e.kind === "supported_by" && !noteToMem[e.target]) {
      noteToMem[e.target] = e.source;
    }
  }
  notes.forEach((n, idx) => {
    const mid = noteToMem[n.id];
    const mp = mid ? pos[mid] : null;
    if (mp) {
      const dx = mp.x - cx;
      const dy = mp.y - cy;
      const len = Math.hypot(dx, dy) || 1;
      const jitter = ((idx % 3) - 1) * 0.16;
      const baseA = Math.atan2(dy, dx) + jitter;
      const dist = len + 34;
      pos[n.id] = {
        x: Math.max(18, Math.min(width - 18, cx + Math.cos(baseA) * dist)),
        y: Math.max(18, Math.min(height - 18, cy + Math.sin(baseA) * dist)),
      };
    } else {
      pos[n.id] = { x: 24 + (idx * 17) % (width - 48), y: height - 22 };
    }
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
          h("div", { className: "sxj-muted", style: { fontSize: "11.5px" } }, `ID: ${modal.memoryId} · 共 ${modal.versions.length} 个版本`)
        ),
        h("button", { className: "sxj-btn-ghost", onClick: () => sxjStore.closeHistory() }, "关闭")
      ),
      modal.loading
        ? h("div", { className: "sxj-muted", style: { padding: "20px 0", textAlign: "center" } }, "加载演化版本中…")
        : modal.error
          ? h("div", { style: { color: "#f43f5e", fontSize: "12.5px" } }, `加载失败：${modal.error}`)
          : modal.versions.length === 0
            ? h("div", { className: "sxj-muted" }, "暂未查到该记忆的历史版本。")
            : h(
                "div",
                { style: { display: "flex", flexDirection: "column", gap: "10px" } },
                ...modal.versions.map((v: any, idx: number) => {
                  const isLatest = idx === modal.versions.length - 1;
                  const payload = v.payload && typeof v.payload === "object" ? v.payload : {};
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
                        background: isLatest ? "rgba(99,102,241,0.10)" : "rgba(148,163,184,0.06)",
                        border: isLatest ? "1px solid rgba(99,102,241,0.42)" : "1px solid rgba(148,163,184,0.18)",
                      },
                    },
                    h(
                      "div",
                      { style: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "6px" } },
                      h(
                        "div",
                        { style: { display: "flex", alignItems: "center", gap: "6px" } },
                        h(
                          "span",
                          {
                            className: isLatest ? "sxj-evo-badge" : "sxj-badge",
                          },
                          `v${v.version ?? idx + 1}${isLatest ? " · 当前生效" : " · 历史版本"}`
                        ),
                        payload.attitude ? h("span", { className: "sxj-muted", style: { fontSize: "11.5px" } }, `态度：${payload.attitude}`) : null
                      ),
                      h("span", { className: "sxj-muted", style: { fontSize: "11px" } }, formatDue(v.updated_at || v.created_at || v.event_time || ""))
                    ),
                    h("div", { style: { fontSize: "13px", fontWeight: 500, marginBottom: "5px" } }, v.summary || v.content || v.title || ""),
                    payload.details && payload.details !== v.summary
                      ? h("div", { className: "sxj-muted", style: { marginBottom: "4px" } }, `细节：${payload.details}`)
                      : null,
                    quotes.length > 0
                      ? h(
                          "div",
                          { style: { marginTop: "6px", paddingTop: "6px", borderTop: "1px dashed rgba(148,163,184,0.22)" } },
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

export function MemoryGraphView(props: { wide?: boolean }) {
  const store = useSxjStore();
  const [subMode, setSubMode] = useState("constellation"); // "constellation" | "evolution"
  const [onlyEvolved, setOnlyEvolved] = useState(false);
  const [showNotes, setShowNotes] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [hoveredId, setHoveredId] = useState("");
  const [selectedNode, setSelectedNode] = useState(null as any);

  useEffect(() => {
    if (!store.graph && !store.graphLoading) {
      void sxjStore.refreshGraph();
    }
  }, []);

  const g = store.graph;
  const counts = g?.counts || {};
  const byType = counts.by_type || {};
  const totalMem = Number(counts.memories_total || 1);

  const visibleGraph = useMemo(() => {
    const rawNodes: any[] = g?.nodes || [];
    const rawEdges: any[] = g?.edges || [];
    const filteredMemIds = new Set(
      rawNodes
        .filter((n) => n.kind === "memory" && (!onlyEvolved || Number(n.version || 1) >= 2))
        .map((n) => n.id)
    );
    const keepEdges = rawEdges.filter((e) => {
      if (e.kind === "belongs_to") return filteredMemIds.has(e.target);
      if (e.kind === "supported_by") return showNotes && filteredMemIds.has(e.source);
      return false;
    });
    const keepNodeIds = new Set<string>([...filteredMemIds]);
    for (const e of keepEdges) {
      keepNodeIds.add(e.source);
      keepNodeIds.add(e.target);
    }
    const nodes = rawNodes.filter((n) => keepNodeIds.has(n.id));
    return { nodes, edges: keepEdges };
  }, [g, onlyEvolved, showNotes]);

  const svgW = props.wide ? 760 : 420;
  const svgH = props.wide ? 410 : 340;
  const pos = useMemo(
    () => computeConstellationLayout(visibleGraph.nodes, visibleGraph.edges, svgW, svgH),
    [visibleGraph, svgW, svgH]
  );

  const connectedToHover = useMemo(() => {
    if (!hoveredId) return null;
    const set = new Set<string>([hoveredId]);
    for (const e of visibleGraph.edges) {
      if (e.source === hoveredId) set.add(e.target);
      if (e.target === hoveredId) set.add(e.source);
    }
    return set;
  }, [hoveredId, visibleGraph.edges]);

  const hoveredNode = useMemo(
    () => visibleGraph.nodes.find((n) => n.id === hoveredId) || null,
    [hoveredId, visibleGraph.nodes]
  );

  const typeBarItems = [
    { key: "semantic", label: "事实", count: Number(byType.semantic || 0), color: TYPE_META.semantic.color },
    { key: "task", label: "待办", count: Number(byType.task || 0), color: TYPE_META.task.color },
    { key: "preference", label: "偏好", count: Number(byType.preference || 0), color: TYPE_META.preference.color },
    { key: "episodic", label: "经历", count: Number(byType.episodic || 0), color: TYPE_META.episodic.color },
  ];

  return h(
    "div",
    null,
    // Top distribution & sub-view controls
    h(
      "div",
      { className: "sxj-card" },
      h(
        "div",
        { className: "sxj-section-title" },
        h(
          "div",
          { style: { display: "flex", alignItems: "center", gap: "8px" } },
          h("span", null, "记忆星图 & 演化谱系"),
          h("span", { className: "sxj-evo-badge" }, `已演化 ${counts.evolved_total ?? 0}`)
        ),
        h(
          "div",
          { style: { display: "flex", gap: "5px" } },
          h(
            "button",
            {
              className: `sxj-chip ${subMode === "constellation" ? "active" : ""}`,
              onClick: () => setSubMode("constellation"),
            },
            "星图"
          ),
          h(
            "button",
            {
              className: `sxj-chip ${subMode === "evolution" ? "active" : ""}`,
              onClick: () => setSubMode("evolution"),
            },
            `演化轴 (${(g?.evolved || []).length})`
          )
        )
      ),
      // Stacked memory distribution bar
      h(
        "div",
        {
          style: {
            display: "flex",
            height: "7px",
            borderRadius: "999px",
            overflow: "hidden",
            background: "rgba(148,163,184,0.14)",
            marginBottom: "8px",
          },
        },
        ...typeBarItems.map((it) =>
          h("div", {
            key: it.key,
            title: `${it.label}: ${it.count}`,
            style: {
              width: `${Math.max(it.count > 0 ? 3 : 0, (it.count / totalMem) * 100)}%`,
              background: it.color,
            },
          })
        )
      ),
      h(
        "div",
        { style: { display: "flex", gap: "10px", flexWrap: "wrap", fontSize: "11.5px", marginBottom: "8px" } },
        ...typeBarItems.map((it) =>
          h(
            "span",
            { key: it.key, style: { display: "inline-flex", alignItems: "center", gap: "4px" } },
            h("span", { style: { width: "7px", height: "7px", borderRadius: "999px", background: it.color } }),
            h("span", { className: "sxj-muted" }, `${it.label} ${it.count}`)
          )
        )
      ),
      // Type filters
      h(
        "div",
        { style: { display: "flex", gap: "5px", flexWrap: "wrap", alignItems: "center" } },
        ...[
          { k: "", l: "全部类型" },
          { k: "preference", l: "偏好" },
          { k: "task", l: "待办" },
          { k: "semantic", l: "事实" },
          { k: "episodic", l: "经历" },
        ].map((f) =>
          h(
            "button",
            {
              key: f.k || "all",
              className: `sxj-chip ${store.graphTypeFilter === f.k ? "active" : ""}`,
              onClick: () => void sxjStore.refreshGraph(f.k),
            },
            f.l
          )
        ),
        subMode === "constellation"
          ? h(
              "button",
              {
                className: `sxj-chip ${onlyEvolved ? "active" : ""}`,
                onClick: () => setOnlyEvolved((v: boolean) => !v),
              },
              "只看演化 v2+"
            )
          : null,
        subMode === "constellation"
          ? h(
              "button",
              {
                className: `sxj-chip ${showNotes ? "active" : ""}`,
                onClick: () => setShowNotes((v: boolean) => !v),
              },
              "显示原文节点"
            )
          : null
      )
    ),

    store.graphError
      ? h("div", { className: "sxj-card", style: { color: "#f43f5e" } }, store.graphError)
      : null,

    // MODE 1: INTERACTIVE SVG CONSTELLATION GRAPH
    subMode === "constellation"
      ? h(
          "div",
          { className: "sxj-card", style: { padding: "10px", position: "relative" } },
          h(
            "div",
            {
              style: {
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: "6px",
                fontSize: "11.5px",
              },
            },
            h("span", { className: "sxj-muted" }, `展示 ${visibleGraph.nodes.filter((n) => n.kind === "memory").length} 张记忆节点 · 金环代表已演化 (点击节点看演变)`),
            h(
              "div",
              { style: { display: "flex", gap: "4px" } },
              h("button", { className: "sxj-btn-ghost", onClick: () => setZoom((z: number) => Math.max(0.75, +(z - 0.15).toFixed(2))) }, "−"),
              h("button", { className: "sxj-btn-ghost", onClick: () => setZoom(1) }, `${Math.round(zoom * 100)}%`),
              h("button", { className: "sxj-btn-ghost", onClick: () => setZoom((z: number) => Math.min(1.8, +(z + 0.15).toFixed(2))) }, "+")
            )
          ),
          h(
            "div",
            {
              style: {
                borderRadius: "10px",
                overflow: "hidden",
                background: "radial-gradient(circle at 50% 45%, rgba(99,102,241,0.13) 0%, rgba(15,23,42,0.55) 78%)",
                border: "1px solid rgba(148,163,184,0.16)",
              },
            },
            h(
              "svg",
              {
                width: "100%",
                height: svgH,
                viewBox: `0 0 ${svgW} ${svgH}`,
                style: { display: "block", userSelect: "none" },
              },
              h(
                "defs",
                null,
                h(
                  "radialGradient",
                  { id: "sxjCoreGrad", cx: "50%", cy: "50%", r: "50%" },
                  h("stop", { offset: "0%", stopColor: "#818cf8" }),
                  h("stop", { offset: "100%", stopColor: "#4f46e5" })
                )
              ),
              h(
                "g",
                {
                  transform: `translate(${svgW / 2}, ${svgH / 2}) scale(${zoom}) translate(${-svgW / 2}, ${-svgH / 2})`,
                },
                // Core -> cluster spokes
                ...visibleGraph.nodes
                  .filter((n) => n.kind === "cluster")
                  .map((c) => {
                    const p = pos[c.id];
                    if (!p) return null;
                    return h("line", {
                      key: `core-${c.id}`,
                      x1: svgW / 2,
                      y1: svgH / 2,
                      x2: p.x,
                      y2: p.y,
                      stroke: "rgba(129,140,248,0.34)",
                      strokeWidth: 1.5,
                      strokeDasharray: "4 3",
                    });
                  }),
                // All edges
                ...visibleGraph.edges.map((e, i) => {
                  const s = pos[e.source];
                  const t = pos[e.target];
                  if (!s || !t) return null;
                  const hi = !connectedToHover || (connectedToHover.has(e.source) && connectedToHover.has(e.target));
                  return h("line", {
                    key: `e-${i}`,
                    x1: s.x,
                    y1: s.y,
                    x2: t.x,
                    y2: t.y,
                    stroke: e.kind === "supported_by" ? "rgba(148,163,184,0.35)" : "rgba(148,163,184,0.28)",
                    strokeWidth: hi && hoveredId ? 1.8 : 1,
                    opacity: hi ? 0.9 : 0.14,
                  });
                }),
                // Center User Core node
                h(
                  "g",
                  null,
                  h("circle", { cx: svgW / 2, cy: svgH / 2, r: 24, fill: "rgba(99,102,241,0.18)" }),
                  h("circle", { cx: svgW / 2, cy: svgH / 2, r: 17, fill: "url(#sxjCoreGrad)", stroke: "#c7d2fe", strokeWidth: 1.5 }),
                  h(
                    "text",
                    { x: svgW / 2, y: svgH / 2 + 4, textAnchor: "middle", fill: "#ffffff", fontSize: 10.5, fontWeight: 700 },
                    "我"
                  )
                ),
                // Nodes
                ...visibleGraph.nodes.map((n) => {
                  const p = pos[n.id];
                  if (!p) return null;
                  const meta = TYPE_META[n.memory_type] || TYPE_META.note;
                  const dimmed = connectedToHover && !connectedToHover.has(n.id);
                  const isEvo = n.kind === "memory" && Number(n.version || 1) >= 2;
                  const r = n.kind === "cluster" ? 13 : n.kind === "note" ? 4.5 : isEvo ? 8.5 : 6.2;

                  return h(
                    "g",
                    {
                      key: n.id,
                      style: { cursor: n.kind === "memory" ? "pointer" : "default", opacity: dimmed ? 0.18 : 1 },
                      onMouseEnter: () => setHoveredId(n.id),
                      onMouseLeave: () => setHoveredId(""),
                      onClick: () => {
                        if (n.kind === "memory") {
                          setSelectedNode(n);
                          void sxjStore.openHistory(n.id, n.title || n.label);
                        }
                      },
                    },
                    isEvo
                      ? h("circle", {
                          cx: p.x,
                          cy: p.y,
                          r: r + 3.5,
                          fill: "none",
                          stroke: "#f59e0b",
                          strokeWidth: 1.6,
                          strokeDasharray: "2.5 2",
                        })
                      : null,
                    h("circle", {
                      cx: p.x,
                      cy: p.y,
                      r,
                      fill: n.kind === "cluster" ? meta.bg : meta.color,
                      stroke: n.kind === "cluster" ? meta.color : "#0f172a",
                      strokeWidth: n.kind === "cluster" ? 1.8 : 1.2,
                    }),
                    n.kind === "cluster" || hoveredId === n.id || selectedNode?.id === n.id
                      ? h(
                          "text",
                          {
                            x: p.x,
                            y: p.y + (n.kind === "cluster" ? 24 : -13),
                            textAnchor: "middle",
                            fill: "#f1f5f9",
                            fontSize: n.kind === "cluster" ? 11 : 10,
                            fontWeight: n.kind === "cluster" ? 700 : 600,
                            style: { paintOrder: "stroke", stroke: "#0f172a", strokeWidth: 3 },
                          },
                          String(n.label || "").slice(0, 14)
                        )
                      : null
                  );
                })
              )
            )
          ),
          // Live hover / selection bar below canvas
          hoveredNode || selectedNode
            ? h(
                "div",
                {
                  style: {
                    marginTop: "8px",
                    padding: "8px 10px",
                    borderRadius: "8px",
                    background: "rgba(99,102,241,0.08)",
                    border: "1px solid rgba(99,102,241,0.24)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: "10px",
                  },
                },
                h(
                  "div",
                  { style: { minWidth: 0 } },
                  h(
                    "div",
                    { style: { fontWeight: 600, fontSize: "12.5px" } },
                    (hoveredNode || selectedNode).title || (hoveredNode || selectedNode).label,
                    (hoveredNode || selectedNode).version >= 2
                      ? h("span", { className: "sxj-evo-badge", style: { marginLeft: "6px" } }, `v${(hoveredNode || selectedNode).version}`)
                      : null
                  ),
                  h(
                    "div",
                    { className: "sxj-muted", style: { overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } },
                    (hoveredNode || selectedNode).summary || (hoveredNode || selectedNode).content || "聚类枢纽节点"
                  )
                ),
                (hoveredNode || selectedNode).kind === "memory"
                  ? h(
                      "button",
                      {
                        className: "sxj-btn-ghost",
                        onClick: () =>
                          void sxjStore.openHistory(
                            (hoveredNode || selectedNode).id,
                            (hoveredNode || selectedNode).title
                          ),
                      },
                      "看演化"
                    )
                  : null
              )
            : null
        )
      : null,

    // MODE 2: EVOLUTION TIMELINE (v2+ cards clickable for diff!)
    subMode === "evolution"
      ? h(
          "div",
          null,
          h(
            "div",
            { className: "sxj-card" },
            h(
              "div",
              { className: "sxj-section-title" },
              h("span", null, `已演化记忆卡片（共 ${(g?.evolved || []).length} 张 · 点击查看 v1→v2 对比）`)
            ),
            (g?.evolved || []).length === 0
              ? h("div", { className: "sxj-muted" }, "当前筛选下暂无多次演化的记忆卡。")
              : h(
                  "div",
                  {
                    style: {
                      display: "grid",
                      gridTemplateColumns: props.wide ? "repeat(2, minmax(0, 1fr))" : "1fr",
                      gap: "8px",
                    },
                  },
                  ...(g?.evolved || []).map((item: any) => {
                    const meta = TYPE_META[item.memory_type] || TYPE_META.semantic;
                    return h(
                      "div",
                      {
                        key: item.id,
                        className: "sxj-card sxj-card-hover",
                        onClick: () => void sxjStore.openHistory(item.id, item.title),
                        style: {
                          marginBottom: 0,
                          cursor: "pointer",
                          borderLeft: `3px solid ${meta.color}`,
                        },
                      },
                      h(
                        "div",
                        { style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px", marginBottom: "4px" } },
                        h("span", { style: { fontWeight: 600, fontSize: "12.5px" } }, item.title),
                        h("span", { className: "sxj-evo-badge" }, `v${item.version} 演化`)
                      ),
                      h("div", { className: "sxj-muted", style: { marginBottom: "4px" } }, item.summary),
                      h(
                        "div",
                        { style: { display: "flex", justifyContent: "space-between", fontSize: "11px", color: "var(--dsw-alias-label-tertiary, #64748b)" } },
                        h("span", null, `${meta.label} · ${item.evidence_count || 0} 条原文依据`),
                        h("span", null, formatDue(item.updated_at || item.event_time || ""))
                      )
                    );
                  })
                )
          )
        )
      : null
  );
}
