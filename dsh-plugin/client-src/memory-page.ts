/* Page 1: "我的记忆" — Collapsible Editable Profile + Hero 3-in-1 (偏好/事实/经历 + inline evolution) + QA/Write with Visual Pipeline */

import {
  h,
  useState,
  useCallback,
  useMemo,
  THEME_PALETTE,
  sxjStore,
  useSxjStore,
  friendlyError,
  formatDue,
} from "./theme-and-store";

export function MyMemoryPage(props: { wide?: boolean }) {
  const store = useSxjStore();
  const data = store.overview;
  const themes: any[] = data?.themes || [];
  const factCards: any[] = data?.fact_cards || [];
  const episodicCards: any[] = data?.episodic_cards || [];

  // 1. Top collapsible editable "个人画像"
  const [profileCollapsed, setProfileCollapsed] = useState(false);
  const [editingChipId, setEditingChipId] = useState("");
  const [editingChipText, setEditingChipText] = useState("");
  const [profileBusyId, setProfileBusyId] = useState("");

  // 2. Middle HERO 3-in-1 selector: "pref" | "fact" | "episodic"
  const [heroMode, setHeroMode] = useState("pref");
  const [selectedTheme, setSelectedTheme] = useState("");
  const [selectedItemId, setSelectedItemId] = useState("");

  // 3. Bottom QA / Remember + 4-step Visual Pipeline
  const [barMode, setBarMode] = useState("ask"); // "ask" | "remember"
  const [barInput, setBarInput] = useState("");
  const [barBusy, setBarBusy] = useState(false);
  const [pipeStage, setPipeStage] = useState(0); // 0=idle, 1..3=running, 4=done
  const [barResult, setBarResult] = useState(null as any);
  const [barLastQ, setBarLastQ] = useState("");
  const [barError, setBarError] = useState("");
  const [fbState, setFbState] = useState("");

  // Profile chips come from top active semantic facts + key preferences with real memory_id
  const profileChips = useMemo(() => {
    const chips: Array<{ id: string; text: string }> = [];
    for (const f of factCards.slice(0, 6)) {
      if (f.id && f.summary) chips.push({ id: f.id, text: f.summary });
    }
    if (chips.length < 4) {
      for (const t of themes) {
        const recs: any[] = t.item_records || [];
        for (const r of recs.slice(0, 1)) {
          if (r.memory_ids?.[0] && r.summary && chips.length < 6) {
            chips.push({ id: r.memory_ids[0], text: r.summary });
          }
        }
      }
    }
    return chips;
  }, [factCards, themes]);

  const activeThemeObj = useMemo(() => {
    if (!themes.length) return null;
    if (selectedTheme) {
      const hit = themes.find((t) => t.theme === selectedTheme);
      if (hit) return hit;
    }
    return themes[0];
  }, [themes, selectedTheme]);

  const saveProfileChip = useCallback(async (id: string) => {
    const next = editingChipText.trim();
    if (!next || profileBusyId) return;
    setProfileBusyId(id);
    try {
      const resp = await fetch("/api/suixinji/memory/edit", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ memory_id: id, action: "update", summary: next, lock_for_user: true }),
      });
      if (resp.ok) {
        setEditingChipId("");
        await sxjStore.refreshOverview();
      }
    } finally {
      setProfileBusyId("");
    }
  }, [editingChipText, profileBusyId]);

  const deleteProfileChip = useCallback(async (id: string) => {
    if (!id || profileBusyId) return;
    setProfileBusyId(id);
    try {
      const resp = await fetch("/api/suixinji/memory/edit", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ memory_id: id, action: "archive", lock_for_user: true }),
      });
      if (resp.ok) {
        await sxjStore.refreshOverview();
      }
    } finally {
      setProfileBusyId("");
    }
  }, [profileBusyId]);

  const toggleItemEvolution = useCallback((memId: string) => {
    if (!memId) return;
    if (selectedItemId === memId) {
      setSelectedItemId("");
      return;
    }
    setSelectedItemId(memId);
    void sxjStore.fetchHistoryInline(memId);
  }, [selectedItemId]);

  const submitBar = useCallback(async () => {
    const text = barInput.trim();
    if (!text || barBusy) return;
    setBarBusy(true);
    setBarError("");
    setBarResult(null);
    setFbState("");
    setPipeStage(1);
    const t1 = setTimeout(() => setPipeStage((s: number) => (s === 1 ? 2 : s)), 350);
    const t2 = setTimeout(() => setPipeStage((s: number) => (s === 2 ? 3 : s)), 950);

    try {
      if (barMode === "remember") {
        const resp = await fetch("/api/suixinji/remember", {
          method: "POST",
          credentials: "same-origin",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ content: text }),
        });
        const json = await resp.json();
        if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
        setBarInput("");
        setPipeStage(4);
        setBarResult({ kind: "remember", note_id: json.note_id, answer: "已记住，后台正在同步抽取并更新画像。" });
        setTimeout(() => void sxjStore.refreshOverview(), 2800);
      } else {
        setBarLastQ(text);
        const resp = await fetch("/api/suixinji/ask", {
          method: "POST",
          credentials: "same-origin",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ question: text }),
        });
        const json = await resp.json();
        if (!resp.ok || !json.ok) throw new Error(json.error || `HTTP ${resp.status}`);
        setPipeStage(4);
        setBarResult({ kind: "ask", ...json });
      }
    } catch (e: any) {
      setPipeStage(0);
      setBarError(friendlyError(String(e?.message || e)));
    } finally {
      clearTimeout(t1);
      clearTimeout(t2);
      setBarBusy(false);
    }
  }, [barMode, barInput, barBusy]);

  const sendFeedback = useCallback(async (rating: "up" | "down") => {
    if (!barLastQ) return;
    setFbState("…");
    try {
      const resp = await fetch("/api/suixinji/feedback", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          question: barLastQ,
          rating,
          observed_summary: String(barResult?.answer || "").slice(0, 180),
        }),
      });
      if (resp.ok) {
        setFbState(rating === "up" ? "已认可" : "已送入飞轮池");
        if (sxjStore.flywheel) void sxjStore.refreshFlywheel();
      }
    } catch {
      setFbState("失败");
    }
  }, [barLastQ, barResult]);

  const renderInlineEvolution = (memId: string) => {
    if (!memId || selectedItemId !== memId) return null;
    const entry = store.historyCache[memId];
    if (!entry || entry.loading) {
      return h("div", { className: "sxj-muted", style: { marginTop: "7px", paddingLeft: "12px", fontSize: "11.5px" } }, "加载演化轨迹中…");
    }
    if (entry.error) {
      return h("div", { style: { marginTop: "7px", paddingLeft: "12px", fontSize: "11.5px", color: "#f43f5e" } }, entry.error);
    }
    const versions: any[] = entry.versions || [];
    if (versions.length === 0) {
      return h("div", { className: "sxj-muted", style: { marginTop: "6px", paddingLeft: "12px", fontSize: "11.5px" } }, "当前仅 1 个初始版本");
    }
    return h(
      "div",
      {
        style: {
          marginTop: "8px",
          marginLeft: "10px",
          padding: "8px 11px",
          borderRadius: "8px",
          background: "rgba(13,16,23,0.72)",
          border: "1px solid rgba(245,158,11,0.28)",
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          gap: "6px",
          fontSize: "12px",
        },
      },
      ...versions.flatMap((v: any, idx: number) => {
        const isLast = idx === versions.length - 1;
        const step = h(
          "span",
          {
            key: `v-${idx}`,
            style: { color: isLast ? "#f8fafc" : "#94a3b8", fontWeight: isLast ? 600 : 400 },
          },
          h("span", { style: { color: isLast ? "#f59e0b" : "#64748b", marginRight: "4px", fontWeight: 600 } }, `v${v.version ?? idx + 1}`),
          String(v.summary || v.content || v.title || "").slice(0, 32),
          isLast ? " (当前)" : ""
        );
        return idx < versions.length - 1
          ? [step, h("span", { key: `a-${idx}`, style: { color: "#64748b" } }, "→")]
          : [step];
      }),
      h(
        "span",
        {
          style: {
            marginLeft: "auto",
            fontSize: "10.5px",
            padding: "1px 6px",
            borderRadius: "999px",
            background: "rgba(245,158,11,0.16)",
            color: "#f59e0b",
            fontWeight: 600,
          },
        },
        versions.length > 1 ? `已演化 · ${versions.length}版` : "初始版本"
      )
    );
  };

  const pipeLabels =
    barMode === "remember"
      ? ["接收原话", "锚定抽取", "索引同步", "已记住"]
      : ["混合检索", "4090精排", "证据核验", "已完成"];

  return h(
    "div",
    {
      className: "sxj-scroll",
      style: { display: "flex", flexDirection: "column", gap: "12px", maxWidth: props.wide ? "1120px" : "100%", margin: props.wide ? "0 auto" : undefined, width: "100%" },
    },
    // ==================== 1. TOP ZONE: Collapsible Editable 个人画像 ====================
    h(
      "div",
      { className: "sxj-panel", style: { padding: profileCollapsed ? "9px 14px" : "11px 14px", flexShrink: 0 } },
      h(
        "div",
        { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" } },
        h(
          "div",
          { style: { display: "flex", alignItems: "center", gap: "7px" } },
          h("span", { style: { fontWeight: 600, fontSize: "13px" } }, "个人画像"),
          profileCollapsed && profileChips.length > 0
            ? h("span", { className: "sxj-muted", style: { fontSize: "11.5px" } }, `${profileChips.length} 项核心特征`)
            : null
        ),
        h(
          "button",
          { className: "sxj-micro-btn", onClick: () => setProfileCollapsed((c: boolean) => !c) },
          profileCollapsed ? "展开 ▼" : "折叠 ▲"
        )
      ),
      !profileCollapsed
        ? h(
            "div",
            { style: { display: "flex", flexWrap: "wrap", gap: "7px", marginTop: "9px" } },
            ...profileChips.map((chip) =>
              editingChipId === chip.id
                ? h(
                    "div",
                    { key: chip.id, style: { display: "inline-flex", alignItems: "center", gap: "5px", maxWidth: "100%" } },
                    h("input", {
                      className: "sxj-input",
                      value: editingChipText,
                      onChange: (e: any) => setEditingChipText(e.target.value),
                      onKeyDown: (e: any) => {
                        if (e.key === "Enter") void saveProfileChip(chip.id);
                        if (e.key === "Escape") setEditingChipId("");
                      },
                      style: { width: "240px", padding: "4px 8px", fontSize: "12px" },
                    }),
                    h("button", { className: "sxj-btn-primary", style: { padding: "4px 9px", fontSize: "11px" }, onClick: () => void saveProfileChip(chip.id) }, "保存"),
                    h("button", { className: "sxj-btn-ghost", style: { padding: "4px 7px", fontSize: "11px" }, onClick: () => setEditingChipId("") }, "取消")
                  )
                : h(
                    "span",
                    { key: chip.id, className: "sxj-profile-chip" },
                    h("span", { style: { maxWidth: "300px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } }, chip.text),
                    h(
                      "button",
                      {
                        className: "sxj-micro-btn",
                        title: "直接修改",
                        onClick: () => {
                          setEditingChipId(chip.id);
                          setEditingChipText(chip.text);
                        },
                      },
                      "✎"
                    ),
                    h(
                      "button",
                      {
                        className: "sxj-micro-btn",
                        title: "停用删除",
                        disabled: profileBusyId === chip.id,
                        onClick: () => void deleteProfileChip(chip.id),
                      },
                      "×"
                    )
                  )
            ),
            profileChips.length === 0 ? h("span", { className: "sxj-muted" }, "暂无画像标签") : null
          )
        : null
    ),

    // ==================== 2. MIDDLE HERO ZONE (LARGEST): 偏好 | 事实 | 经历 ====================
    h(
      "div",
      {
        className: "sxj-panel",
        style: { flex: "1 0 auto", minHeight: props.wide ? "350px" : "280px", display: "flex", flexDirection: "column" },
      },
      h(
        "div",
        { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", marginBottom: "12px" } },
        h(
          "span",
          { style: { fontWeight: 600, fontSize: "13.5px" } },
          heroMode === "pref" ? "偏好清单" : heroMode === "fact" ? "事实档案" : "个人经历"
        ),
        // Compact 3-in-1 pill (minimal footprint!)
        h(
          "div",
          { className: "sxj-seg" },
          h("button", { className: `sxj-seg-btn ${heroMode === "pref" ? "active" : ""}`, onClick: () => { setHeroMode("pref"); setSelectedItemId(""); } }, "偏好"),
          h("button", { className: `sxj-seg-btn ${heroMode === "fact" ? "active" : ""}`, onClick: () => { setHeroMode("fact"); setSelectedItemId(""); } }, "事实"),
          h("button", { className: `sxj-seg-btn ${heroMode === "episodic" ? "active" : ""}`, onClick: () => { setHeroMode("episodic"); setSelectedItemId(""); } }, "经历")
        )
      ),

      // Mode A: 偏好 (Tactile Category Tiles + Single-Expanded List + Inline Evolution)
      heroMode === "pref"
        ? h(
            "div",
            { style: { display: "flex", flexDirection: "column", gap: "12px", flex: 1 } },
            h(
              "div",
              {
                style: {
                  display: "grid",
                  gridTemplateColumns: props.wide ? "repeat(auto-fill, minmax(150px, 1fr))" : "repeat(2, minmax(0, 1fr))",
                  gap: "8px",
                },
              },
              ...themes.map((t, idx) => {
                const pal = THEME_PALETTE[idx % THEME_PALETTE.length];
                const isActive = activeThemeObj?.theme === t.theme;
                return h(
                  "div",
                  {
                    key: t.theme,
                    className: "sxj-tile",
                    onClick: () => {
                      setSelectedTheme(t.theme);
                      setSelectedItemId("");
                    },
                    style: {
                      background: isActive ? pal.bg : "rgba(148,163,184,0.04)",
                      borderColor: isActive ? pal.border : "rgba(148,163,184,0.14)",
                      boxShadow: isActive ? `0 0 18px ${pal.bg}` : "none",
                    },
                  },
                  h(
                    "span",
                    { style: { display: "inline-flex", alignItems: "center", gap: "7px", fontWeight: 600, fontSize: "13px", color: isActive ? pal.color : "inherit" } },
                    h("span", { style: { width: "8px", height: "8px", borderRadius: "999px", background: pal.color } }),
                    t.theme
                  ),
                  h("span", { style: { fontSize: "12px", color: isActive ? pal.color : "#94a3b8", fontWeight: 600 } }, String(t.count ?? (t.items || []).length))
                );
              })
            ),
            activeThemeObj
              ? h(
                  "div",
                  {
                    style: {
                      flex: 1,
                      maxHeight: props.wide ? "320px" : "260px",
                      overflowY: "auto",
                      display: "flex",
                      flexDirection: "column",
                      gap: "2px",
                      paddingTop: "4px",
                      borderTop: "1px solid rgba(148,163,184,0.12)",
                    },
                  },
                  ...(activeThemeObj.item_records?.length
                    ? activeThemeObj.item_records
                    : (activeThemeObj.items || []).map((s: string) => ({ summary: s, memory_ids: [] }))
                  ).map((rec: any, i: number) => {
                    const memId = rec.memory_ids?.[0] || "";
                    const isSel = Boolean(memId && selectedItemId === memId);
                    return h(
                      "div",
                      {
                        key: memId || i,
                        className: `sxj-item-row ${isSel ? "selected" : ""}`,
                        onClick: () => toggleItemEvolution(memId),
                      },
                      h(
                        "div",
                        { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" } },
                        h(
                          "span",
                          { style: { fontSize: "13px" } },
                          h("span", { style: { color: "#f59e0b", marginRight: "8px" } }, "•"),
                          rec.summary
                        ),
                        memId
                          ? h("span", { className: "sxj-muted", style: { fontSize: "11px", flexShrink: 0 } }, isSel ? "收起" : "演化 ›")
                          : null
                      ),
                      renderInlineEvolution(memId)
                    );
                  })
                )
              : h("div", { className: "sxj-muted" }, "暂无偏好分类")
          )
        : null,

      // Mode B: 事实档案
      heroMode === "fact"
        ? h(
            "div",
            { style: { display: "flex", flexDirection: "column", gap: "4px", maxHeight: "360px", overflowY: "auto" } },
            ...factCards.map((f: any, idx: number) => {
              const isSel = selectedItemId === f.id;
              return h(
                "div",
                { key: f.id || idx, className: `sxj-item-row ${isSel ? "selected" : ""}`, onClick: () => toggleItemEvolution(f.id) },
                h(
                  "div",
                  { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" } },
                  h(
                    "span",
                    { style: { fontSize: "13px" } },
                    h("span", { style: { color: "#6366f1", marginRight: "8px" } }, "•"),
                    f.summary
                  ),
                  f.version >= 2
                    ? h("span", { style: { fontSize: "10.5px", color: "#f59e0b", flexShrink: 0 } }, `v${f.version} 演化 ›`)
                    : h("span", { className: "sxj-muted", style: { fontSize: "11px", flexShrink: 0 } }, "详情 ›")
                ),
                renderInlineEvolution(f.id)
              );
            }),
            factCards.length === 0 ? h("div", { className: "sxj-muted" }, "暂无稳定事实记录") : null
          )
        : null,

      // Mode C: 个人经历
      heroMode === "episodic"
        ? h(
            "div",
            { style: { display: "flex", flexDirection: "column", gap: "4px", maxHeight: "360px", overflowY: "auto" } },
            ...episodicCards.map((ep: any, idx: number) => {
              const isSel = selectedItemId === ep.id;
              return h(
                "div",
                { key: ep.id || idx, className: `sxj-item-row ${isSel ? "selected" : ""}`, onClick: () => toggleItemEvolution(ep.id) },
                h(
                  "div",
                  { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" } },
                  h(
                    "span",
                    { style: { fontSize: "13px" } },
                    h("span", { style: { color: "#10b981", marginRight: "8px" } }, "•"),
                    ep.summary
                  ),
                  ep.event_time
                    ? h("span", { className: "sxj-muted", style: { fontSize: "11px", flexShrink: 0 } }, formatDue(ep.event_time).slice(0, 10))
                    : null
                ),
                renderInlineEvolution(ep.id)
              );
            }),
            episodicCards.length === 0 ? h("div", { className: "sxj-muted" }, "暂无事件经历记录") : null
          )
        : null
    ),

    // ==================== 3. BOTTOM ZONE: 问答与键入新消息 + 可视化处理流 ====================
    h(
      "div",
      { className: "sxj-panel", style: { flexShrink: 0 } },
      h(
        "div",
        { style: { display: "flex", alignItems: "center", gap: "8px" } },
        h(
          "div",
          { className: "sxj-seg" },
          h("button", { className: `sxj-seg-btn ${barMode === "ask" ? "active" : ""}`, onClick: () => setBarMode("ask") }, "问记忆"),
          h("button", { className: `sxj-seg-btn ${barMode === "remember" ? "active" : ""}`, onClick: () => setBarMode("remember") }, "记一条")
        ),
        h("input", {
          className: "sxj-input",
          value: barInput,
          onChange: (e: any) => setBarInput(e.target.value),
          onKeyDown: (e: any) => {
            if (e.key === "Enter") void submitBar();
          },
          placeholder: barMode === "ask" ? "问任何记忆，如：我最近对牛奶的喜好有变化吗？" : "输入新偏好、事实或待办，如：周五下午三点开评审会",
        }),
        h("button", { className: "sxj-btn-primary", disabled: barBusy, onClick: () => void submitBar() }, barBusy ? "…" : "→")
      ),

      // 4-step Visual Processing Pipeline Strip
      pipeStage > 0
        ? h(
            "div",
            { style: { display: "flex", alignItems: "center", gap: "6px", marginTop: "9px", flexWrap: "wrap", fontSize: "11.5px" } },
            ...pipeLabels.flatMap((lbl, i) => {
              const stepNum = i + 1;
              const done = pipeStage >= stepNum;
              const isFinal = stepNum === 4 && pipeStage === 4;
              const pill = h(
                "span",
                {
                  key: lbl,
                  style: {
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "4px",
                    color: isFinal ? "#10b981" : done ? "#c7d2fe" : "#64748b",
                    fontWeight: done ? 600 : 400,
                  },
                },
                h("span", { style: { color: isFinal ? "#10b981" : done ? "#818cf8" : "#475569" } }, isFinal ? "✓" : "●"),
                lbl
              );
              return i < pipeLabels.length - 1
                ? [pill, h("span", { key: `sep-${i}`, style: { width: "18px", height: "1px", background: done ? "rgba(129,140,248,0.45)" : "rgba(148,163,184,0.18)" } })]
                : [pill];
            })
          )
        : null,

      barError ? h("div", { style: { marginTop: "8px", fontSize: "12px", color: "#f43f5e" } }, barError) : null,

      barResult
        ? h(
            "div",
            { style: { marginTop: "8px", display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: "10px" } },
            h(
              "div",
              { style: { fontSize: "12.5px", lineHeight: 1.55, flex: 1 } },
              h("div", null, barResult.answer),
              Array.isArray(barResult.citations) && barResult.citations.length > 0
                ? h(
                    "div",
                    { className: "sxj-muted", style: { fontSize: "11.5px", marginTop: "4px" } },
                    `[${barResult.citations[0].handle || "E1"}] ${barResult.citations[0].quote}`
                  )
                : null
            ),
            barResult.kind === "ask"
              ? fbState
                ? h("span", { style: { fontSize: "11.5px", color: "#10b981", flexShrink: 0 } }, fbState)
                : h(
                    "div",
                    { style: { display: "flex", gap: "4px", flexShrink: 0 } },
                    h("button", { className: "sxj-btn-ghost", onClick: () => void sendFeedback("up") }, "👍"),
                    h("button", { className: "sxj-btn-ghost", onClick: () => void sendFeedback("down") }, "👎")
                  )
              : null
          )
        : null
    )
  );
}
