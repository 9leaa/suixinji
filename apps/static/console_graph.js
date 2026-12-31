// 记忆溯源关系图谱（SVG 交互高亮）与双时间演变轴
let _graphCache = null;
let _selectedNodeId = null;

window.loadMemoryGraph = async function () {
  const mtype = $("graphTypeFilter")?.value || "";
  const url = `/api/graph?space_id=${encodeURIComponent(state.spaceId)}&limit=28&memory_type=${encodeURIComponent(mtype)}`;
  const data = await api(url);
  _graphCache = data;
  _selectedNodeId = null;
  $("graphStatsPill").textContent = `记忆 ${data.counts.memories} · 原话 ${data.counts.notes} · 标签 ${data.counts.tags} · 边 ${data.counts.edges}`;
  renderProvenanceSvg(data);
  renderBiTemporalTimeline(data.timeline || []);
  $("graphNodeInspector").innerHTML = `<div class="empty-state" style="padding:22px">点击左侧图谱中的任意节点，高亮完整证据溯源链并检查双时间信息。</div>`;
};

function renderProvenanceSvg(data) {
  const mems = (data.nodes || []).filter((n) => n.kind === "memory").slice(0, 14);
  if (!mems.length) {
    $("graphCanvas").innerHTML = `<div class="empty-state" style="margin:14px">当前空间暂无可展示的溯源图谱</div>`;
    return;
  }
  const memSet = new Set(mems.map((m) => m.id));
  const edges = (data.edges || []).filter((e) => memSet.has(e.source));
  const noteIds = new Set(edges.filter((e) => e.kind === "supported_by").map((e) => e.target));
  const tagIds = new Set(edges.filter((e) => e.kind === "tagged_as").map((e) => e.target));
  const notes = (data.nodes || []).filter((n) => n.kind === "note" && noteIds.has(n.id)).slice(0, 14);
  const tags = (data.nodes || []).filter((n) => n.kind === "tag" && tagIds.has(n.id)).slice(0, 12);
  const visNoteSet = new Set(notes.map((n) => n.id));
  const visTagSet = new Set(tags.map((t) => t.id));
  const visEdges = edges.filter(
    (e) => (e.kind === "supported_by" && visNoteSet.has(e.target)) || (e.kind === "tagged_as" && visTagSet.has(e.target))
  );
  $("graphStatsPill").textContent = `标签 ${tags.length} · 记忆 ${mems.length} · 原话 ${notes.length} · 边 ${visEdges.length}`;

  const maxRows = Math.max(mems.length, notes.length, tags.length, 4);
  const W = 820, H = Math.max(320, 56 + maxRows * 34);
  const pos = {};
  const layoutCol = (arr, x) => {
    const gap = (H - 64) / Math.max(1, arr.length);
    arr.forEach((n, i) => { pos[n.id] = { x, y: 42 + gap * (i + 0.5), node: n }; });
  };
  layoutCol(tags, 95);
  layoutCol(mems, 405);
  layoutCol(notes, 710);

  const connected = new Set();
  if (_selectedNodeId) {
    connected.add(_selectedNodeId);
    edges.forEach((e) => {
      if (e.source === _selectedNodeId || e.target === _selectedNodeId) {
        connected.add(e.source);
        connected.add(e.target);
      }
    });
  }

  const edgeSvg = edges.map((e) => {
    const a = pos[e.source], b = pos[e.target];
    if (!a || !b) return "";
    const hi = !_selectedNodeId || (connected.has(e.source) && connected.has(e.target));
    const col = e.kind === "supported_by" ? "#0f766e" : "#6d28d9";
    const mx = (a.x + b.x) / 2;
    return `<path d="M${a.x},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x},${b.y}" fill="none" stroke="${col}" stroke-width="${hi && _selectedNodeId ? 2.2 : 1.1}" opacity="${hi ? 0.62 : 0.1}"/>`;
  }).join("");

  const typeCol = { semantic: "#1d4ed8", preference: "#6d28d9", task: "#b45309", episodic: "#0f766e" };
  const nodeSvg = Object.values(pos).map(({ x, y, node }) => {
    const hi = !_selectedNodeId || connected.has(node.id);
    const op = hi ? 1 : 0.2;
    const isSel = node.id === _selectedNodeId;
    if (node.kind === "tag") {
      return `<g style="cursor:pointer;opacity:${op}" onclick="selectGraphNode('${esc(node.id)}')">
        <rect x="${x - 62}" y="${y - 11}" width="124" height="22" rx="11" fill="#f5f1fe" stroke="${isSel ? "#6d28d9" : "#ddd0fb"}" stroke-width="${isSel ? 2 : 1}"/>
        <text x="${x}" y="${y + 4}" text-anchor="middle" font-size="10.5" fill="#6d28d9" font-weight="600">${esc(node.label.slice(0, 14))}</text>
      </g>`;
    }
    if (node.kind === "memory") {
      const c = typeCol[node.memory_type] || "#1c1917";
      return `<g style="cursor:pointer;opacity:${op}" onclick="selectGraphNode('${esc(node.id)}')">
        <rect x="${x - 108}" y="${y - 13}" width="216" height="26" rx="8" fill="#ffffff" stroke="${isSel ? c : "#d3cec2"}" stroke-width="${isSel ? 2.2 : 1}"/>
        <circle cx="${x - 95}" cy="${y}" r="4" fill="${c}"/>
        <text x="${x - 84}" y="${y + 4}" font-size="11" fill="#1c1917" font-weight="600">${esc(node.label.slice(0, 15))} (v${node.version})</text>
      </g>`;
    }
    return `<g style="cursor:pointer;opacity:${op}" onclick="selectGraphNode('${esc(node.id)}')">
      <rect x="${x - 98}" y="${y - 12}" width="196" height="24" rx="7" fill="#edf7f5" stroke="${isSel ? "#0f766e" : "#bfe3dc"}" stroke-width="${isSel ? 2 : 1}"/>
      <text x="${x - 88}" y="${y + 4}" font-size="10.5" fill="#0f766e">${esc(node.label.slice(0, 15))}… (r${node.revision})</text>
    </g>`;
  }).join("");

  $("graphCanvas").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block">
      <text x="95" y="20" text-anchor="middle" font-size="11" font-weight="700" fill="#6d28d9">主题标签</text>
      <text x="405" y="20" text-anchor="middle" font-size="11" font-weight="700" fill="#1c1917">结构化记忆卡</text>
      <text x="710" y="20" text-anchor="middle" font-size="11" font-weight="700" fill="#0f766e">原话证据</text>
      ${edgeSvg}${nodeSvg}
    </svg>
  `;
}

function selectGraphNode(id) {
  _selectedNodeId = (_selectedNodeId === id) ? null : id;
  if (!_graphCache) return;
  renderProvenanceSvg(_graphCache);
  const node = (_graphCache.nodes || []).find((n) => n.id === _selectedNodeId);
  if (!node) {
    $("graphNodeInspector").innerHTML = `<div class="empty-state" style="padding:20px">已取消选中，点击任意节点查看详情。</div>`;
    return;
  }
  const relEdges = (_graphCache.edges || []).filter((e) => e.source === node.id || e.target === node.id);
  if (node.kind === "memory") {
    $("graphNodeInspector").innerHTML = `
      <div class="row-between" style="margin-bottom:8px">
        <strong style="font-size:13.5px">${esc(node.title)}</strong>
        <span class="tag tag-plum tag-mono">${esc(node.memory_type)} · v${node.version}</span>
      </div>
      <div style="font-size:12.5px;color:var(--ink-secondary);margin-bottom:10px">${esc(node.summary)}</div>
      <div class="entry-card" style="font-size:12px;margin-bottom:10px;background:var(--surface)">
        <div><strong>现实发生时间：</strong><span style="font-family:var(--font-mono)">${esc((node.event_time || "").slice(0, 19).replace("T", " "))}</span></div>
        <div><strong>系统入库时间：</strong><span style="font-family:var(--font-mono)">${esc((node.created_at || "").slice(0, 19).replace("T", " "))}</span></div>
        <div><strong>关联边数：</strong>${relEdges.length} 条 · ${node.user_locked ? "用户已锁定" : "自动演化"}</div>
      </div>
      <button class="btn btn-primary btn-sm" onclick="openHistoryModal(${JSON.stringify(String(node.id || "")).replace(/"/g, "&quot;")}, ${JSON.stringify(String(node.title || "")).replace(/"/g, "&quot;")})">查看演化过程</button>
    `;
  } else if (node.kind === "note") {
    $("graphNodeInspector").innerHTML = `
      <div class="row-between" style="margin-bottom:8px">
        <strong>原始记录证据</strong><span class="tag tag-teal tag-mono">rev.${node.revision}</span>
      </div>
      <div class="entry-card" style="font-size:12.5px;margin-bottom:8px">${esc(node.content)}</div>
      <div style="font-size:11.5px;color:var(--ink-muted)">发生时间：${esc((node.event_time || "").slice(0, 19).replace("T", " "))} · 支撑 ${relEdges.length} 张记忆卡</div>
    `;
  } else {
    $("graphNodeInspector").innerHTML = `<strong>主题标签 ${esc(node.label)}</strong><div style="font-size:12px;color:var(--ink-muted);margin-top:6px">关联 ${relEdges.length} 张记忆卡</div>`;
  }
}

function renderBiTemporalTimeline(items) {
  $("biTemporalList").innerHTML = items.slice(0, 16).map((it) => {
    const sid = JSON.stringify(String(it.id || "")).replace(/"/g, "&quot;");
    const stitle = JSON.stringify(String(it.title || "")).replace(/"/g, "&quot;");
    const hasEvo = Number(it.version || 1) > 1;
    return `
    <div class="entry-card type-${esc(it.memory_type || "semantic")}" style="cursor:pointer" title="点击查看版本演化过程" onclick="openHistoryModal(${sid}, ${stitle})">
      <div class="row-between">
        <div class="row">
          <span class="tag tag-teal tag-mono">发生 ${(it.event_time || "").slice(0, 10)}</span>
          <strong style="font-size:13px">${esc(it.title)}</strong>
          <span class="tag ${hasEvo ? "tag-plum" : "tag-mono"}">v${it.version}${hasEvo ? " · 已演化" : ""}</span>
        </div>
        <span style="font-size:11px;color:var(--ink-muted);font-family:var(--font-mono)">入库 ${(it.created_at || "").slice(0, 10)} · ${it.evidence_count} 条证据 · 点看演化</span>
      </div>
      <div style="font-size:12.5px;color:var(--ink-secondary);margin-top:4px">${esc(it.summary)}</div>
    </div>
  `;
  }).join("") || `<div class="empty-state">暂无双时间轴记录</div>`;
}
