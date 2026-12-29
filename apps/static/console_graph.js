// Mem0 / Zep 风格：记忆溯源关系图谱（SVG 交互高亮）+ 双时间演变轴（event_time vs created_at）
let _graphCache = null;
let _selectedNodeId = null;

window.loadMemoryGraph = async function () {
  const mtype = $("graphTypeFilter")?.value || "";
  const url = `/api/graph?space_id=${encodeURIComponent(state.spaceId)}&limit=28&memory_type=${encodeURIComponent(mtype)}`;
  const data = await api(url);
  _graphCache = data;
  _selectedNodeId = null;
  $("graphStatsPill").textContent = `记忆 ${data.counts.memories} · 原话 ${data.counts.notes} · 标签 ${data.counts.tags} · 溯源边 ${data.counts.edges}`;
  renderProvenanceSvg(data);
  renderBiTemporalTimeline(data.timeline || []);
  $("graphNodeInspector").innerHTML = `<div style="color:var(--muted);font-size:12.5px">点击左侧图谱中的任意「记忆卡」或「原话」节点，高亮完整证据溯源链并检查双时间元信息。</div>`;
};

function renderProvenanceSvg(data) {
  const mems = (data.nodes || []).filter((n) => n.kind === "memory").slice(0, 14);
  const memSet = new Set(mems.map((m) => m.id));
  const edges = (data.edges || []).filter((e) => memSet.has(e.source));
  const noteIds = new Set(edges.filter((e) => e.kind === "supported_by").map((e) => e.target));
  const tagIds = new Set(edges.filter((e) => e.kind === "tagged_as").map((e) => e.target));
  const notes = (data.nodes || []).filter((n) => n.kind === "note" && noteIds.has(n.id)).slice(0, 14);
  const tags = (data.nodes || []).filter((n) => n.kind === "tag" && tagIds.has(n.id)).slice(0, 12);
  const visNoteSet = new Set(notes.map((n) => n.id));
  const visTagSet = new Set(tags.map((t) => t.id));
  const visEdges = edges.filter((e) => (e.kind === "supported_by" && visNoteSet.has(e.target)) || (e.kind === "tagged_as" && visTagSet.has(e.target)));
  $("graphStatsPill").textContent = `展示：聚类 ${tags.length} · 记忆 ${mems.length} · 原话 ${notes.length} · 边 ${visEdges.length}`;

  const maxRows = Math.max(mems.length, notes.length, tags.length, 4);
  const W = 820, H = Math.max(340, 56 + maxRows * 34);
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
    const col = e.kind === "supported_by" ? "#2563eb" : "#8b5cf6";
    const mx = (a.x + b.x) / 2;
    return `<path d="M${a.x},${a.y} C${mx},${a.y} ${mx},${b.y} ${b.x},${b.y}" fill="none" stroke="${col}" stroke-width="${hi && _selectedNodeId ? 2.2 : 1.1}" opacity="${hi ? 0.65 : 0.12}"/>`;
  }).join("");

  const typeCol = { semantic: "#2563eb", preference: "#7c3aed", task: "#d97706", episodic: "#059669" };
  const nodeSvg = Object.values(pos).map(({ x, y, node }) => {
    const hi = !_selectedNodeId || connected.has(node.id);
    const op = hi ? 1 : 0.22;
    const isSel = node.id === _selectedNodeId;
    if (node.kind === "tag") {
      return `<g style="cursor:pointer;opacity:${op}" onclick="selectGraphNode('${esc(node.id)}')">
        <rect x="${x - 62}" y="${y - 11}" width="124" height="22" rx="11" fill="#f5f3ff" stroke="${isSel ? "#7c3aed" : "#ddd6fe"}" stroke-width="${isSel ? 2 : 1}"/>
        <text x="${x}" y="${y + 4}" text-anchor="middle" font-size="10.5" fill="#6d28d9" font-weight="600">${esc(node.label.slice(0, 14))}</text>
      </g>`;
    }
    if (node.kind === "memory") {
      const c = typeCol[node.memory_type] || "#2563eb";
      return `<g style="cursor:pointer;opacity:${op}" onclick="selectGraphNode('${esc(node.id)}')">
        <rect x="${x - 108}" y="${y - 13}" width="216" height="26" rx="8" fill="#fff" stroke="${isSel ? c : "#cbd5e1"}" stroke-width="${isSel ? 2.4 : 1.2}"/>
        <circle cx="${x - 95}" cy="${y}" r="4.5" fill="${c}"/>
        <text x="${x - 84}" y="${y + 4}" font-size="11" fill="#0f172a" font-weight="600">${esc(node.label.slice(0, 15))} (v${node.version})</text>
      </g>`;
    }
    return `<g style="cursor:pointer;opacity:${op}" onclick="selectGraphNode('${esc(node.id)}')">
      <rect x="${x - 98}" y="${y - 12}" width="196" height="24" rx="7" fill="#eff6ff" stroke="${isSel ? "#2563eb" : "#bfdbfe"}" stroke-width="${isSel ? 2.2 : 1}"/>
      <text x="${x - 88}" y="${y + 4}" font-size="10.5" fill="#1e3a8a">${esc(node.label.slice(0, 15))}… (r${node.revision})</text>
    </g>`;
  }).join("");

  $("graphCanvas").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block">
      <text x="95" y="20" text-anchor="middle" font-size="11.5" font-weight="700" fill="#7c3aed">主题标签聚类</text>
      <text x="405" y="20" text-anchor="middle" font-size="11.5" font-weight="700" fill="#0f172a">结构化记忆卡（事实/偏好/待办/经历）</text>
      <text x="710" y="20" text-anchor="middle" font-size="11.5" font-weight="700" fill="#2563eb">溯源原话证据（带修订号）</text>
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
    $("graphNodeInspector").innerHTML = `<div style="color:var(--muted);font-size:12.5px">已取消选中，点击任意节点查看详情。</div>`;
    return;
  }
  const relEdges = (_graphCache.edges || []).filter((e) => e.source === node.id || e.target === node.id);
  if (node.kind === "memory") {
    $("graphNodeInspector").innerHTML = `
      <div class="row" style="justify-content:space-between;margin-bottom:6px">
        <strong>${esc(node.title)}</strong>
        <span class="pill pill-violet">${esc(node.memory_type)} · v${node.version}</span>
      </div>
      <div style="font-size:12.5px;color:#334155;margin-bottom:8px">${esc(node.summary)}</div>
      <div class="item-box" style="font-size:11.5px;margin-bottom:8px">
        <div><strong>现实发生时间 (event_time)：</strong>${esc((node.event_time || "").slice(0, 19).replace("T", " "))}</div>
        <div><strong>系统入库时间 (created_at)：</strong>${esc((node.created_at || "").slice(0, 19).replace("T", " "))}</div>
        <div><strong>关联证据与标签边数：</strong>${relEdges.length} 条 · ${node.user_locked ? "🔒 用户已锁定" : "自动演化中"}</div>
      </div>
      <button class="btn btn-sm btn-primary" onclick="openHistoryModal('${esc(node.id)}', '${esc(node.title)}')">查看完整版本演变历史</button>
    `;
  } else if (node.kind === "note") {
    $("graphNodeInspector").innerHTML = `
      <div class="row" style="justify-content:space-between;margin-bottom:6px">
        <strong>原始记录证据</strong><span class="pill pill-blue">rev.${node.revision}</span>
      </div>
      <div style="font-size:12.5px;color:#0f172a;margin-bottom:8px">${esc(node.content)}</div>
      <div style="font-size:11.5px;color:var(--muted)">发生时间：${esc((node.event_time || "").slice(0, 19).replace("T", " "))} · 支撑 ${relEdges.length} 张记忆卡</div>
    `;
  } else {
    $("graphNodeInspector").innerHTML = `<strong>主题标签 ${esc(node.label)}</strong><div style="font-size:12px;color:var(--muted);margin-top:4px">关联 ${relEdges.length} 张记忆卡</div>`;
  }
}

function renderBiTemporalTimeline(items) {
  $("biTemporalList").innerHTML = items.slice(0, 16).map((it) => `
    <div class="item-box" style="padding:8px 10px">
      <div class="row" style="justify-content:space-between">
        <div class="row">
          <span class="pill pill-cyan">发生 ${(it.event_time || "").slice(0, 10)}</span>
          <strong style="font-size:12.5px">${esc(it.title)}</strong>
          <span class="pill">v${it.version}</span>
        </div>
        <span style="font-size:11px;color:var(--muted)">入库 ${(it.created_at || "").slice(0, 10)} · ${it.evidence_count} 条证据</span>
      </div>
      <div style="font-size:12px;color:#334155;margin-top:3px">${esc(it.summary)}</div>
    </div>
  `).join("") || `<div style="color:var(--muted);font-size:12px">暂无时间轴记录</div>`;
}
