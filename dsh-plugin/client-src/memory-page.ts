/* Page 1: "我的记忆" — Notion/Linear Minimal Chrome, Single-Row Category Pills, Live Split Evolution Inspector, Sticky Bottom QA/Write Dock */

import {
  h,
  useState,
  useEffect,
  useCallback,
  useMemo,
  THEME_PALETTE,
  sxjStore,
  useSxjStore,
  friendlyError,
  formatDue,
} from "./theme-and-store";

export function MyMemoryPage(props: { width: number }) {
  const store = useSxjStore();
  const isDesktop = props.width >= 760;
  const data = store.overview;
  const themes: any[] = data?.themes || [];
  const factCards: any[] = data?.fact_cards || [];
  const episodicCards: any[] = data?.episodic_cards || [];

  // 1. Collapsible & expandable full personal portrait (Notion-style flowing editable prose!)
  const [profileState, setProfileState] = useState("compact"); // "collapsed" | "compact" | "expanded"
  const [profileFilter, setProfileFilter] = useState("all"); // "all" | "semantic" | "preference"
  const [editingChipId, setEditingChipId] = useState("");
  const [editingChipText, setEditingChipText] = useState("");
  const [profileBusyId, setProfileBusyId] = useState("");

  // 2. Center hero 3-in-1 (only 1 of 偏好 | 事实 | 经历 shown!)
  const [heroMode, setHeroMode] = useState("pref");
  const [selectedTheme, setSelectedTheme] = useState("");
  const [selectedItemId, setSelectedItemId] = useState("");
  const [selectedItemText, setSelectedItemText] = useState("");

  // 3. Sticky bottom QA & Write dock + 4-step pipeline
  const [barMode, setBarMode] = useState("ask");
  const [barInput, setBarInput] = useState("");
  const [barBusy, setBarBusy] = useState(false);
  const [pipeStage, setPipeStage] = useState(0);
  const [barResult, setBarResult] = useState(null as any);
  const [barLastQ, setBarLastQ] = useState("");
  const [barError, setBarError] = useState("");
  const [fbState, setFbState] = useState("");

  const allProfileItems = useMemo(() => {
    const raw: any[] = Array.isArray(data?.profile_items) ? data.profile_items : [];
    if (raw.length > 0) {
      return raw
        .filter((x) => x && x.summary)
        .map((x) => ({
          id: String(x.id || ""),
          memory_type: String(x.memory_type || "semantic"),
          title: String(x.title || ""),
          text: String(x.summary || "").trim(),
          version: Number(x.version || 1),
        }));
    }
    // Fallback if older host proxy hasn't returned profile_items yet
    const out: Array<{ id: string; memory_type: string; title: string; text: string; version: number }> = [];
    for (const f of factCards) {
      if (f.summary) out.push({ id: f.id || "", memory_type: "semantic", title: f.title || "", text: f.summary, version: Number(f.version || 1) });
    }
    for (const t of themes) {
      for (const r of t.item_records || []) {
        if (r.summary) out.push({ id: r.memory_ids?.[0] || "", memory_type: "preference", title: t.theme || "", text: r.summary, version: 1 });
      }
    }
    return out;
  }, [data?.profile_items, factCards, themes]);

  const visibleProfileItems = useMemo(() => {
    if (profileFilter === "all") return allProfileItems;
    return allProfileItems.filter((x) => x.memory_type === profileFilter);
  }, [allProfileItems, profileFilter]);

  const profileFactCount = useMemo(
    () => allProfileItems.filter((x) => x.memory_type === "semantic").length,
    [allProfileItems]
  );
  const profilePrefCount = useMemo(
    () => allProfileItems.filter((x) => x.memory_type === "preference").length,
    [allProfileItems]
  );

  const activeThemeObj = useMemo(() => {
    if (!themes.length) return null;
    return (selectedTheme && themes.find((t) => t.theme === selectedTheme)) || themes[0];
  }, [themes, selectedTheme]);

  // Auto-select first item in desktop split mode so Evolution Inspector is immediately rich & alive!
  const activePrefRecords = useMemo(() => {
    if (!activeThemeObj) return [];
    return activeThemeObj.item_records?.length
      ? activeThemeObj.item_records
      : (activeThemeObj.items || []).map((s: string) => ({ summary: s, memory_ids: [] }));
  }, [activeThemeObj]);

  useEffect(() => {
    if (!isDesktop) return;
    if (heroMode === "pref" && activePrefRecords.length > 0) {
      const hasCurrent = activePrefRecords.some((r: any) => r.memory_ids?.[0] === selectedItemId);
      if (!hasCurrent) {
        const first = activePrefRecords.find((r: any) => r.memory_ids?.[0]) || activePrefRecords[0];
        const mid = first?.memory_ids?.[0] || "";
        if (mid) {
          setSelectedItemId(mid);
          setSelectedItemText(first.summary || "");
          void sxjStore.fetchHistoryInline(mid);
        }
      }
    } else if (heroMode === "fact" && factCards.length > 0 && !factCards.some((f) => f.id === selectedItemId)) {
      setSelectedItemId(factCards[0].id);
      setSelectedItemText(factCards[0].summary);
      void sxjStore.fetchHistoryInline(factCards[0].id);
    } else if (heroMode === "episodic" && episodicCards.length > 0 && !episodicCards.some((e) => e.id === selectedItemId)) {
      setSelectedItemId(episodicCards[0].id);
      setSelectedItemText(episodicCards[0].summary);
      void sxjStore.fetchHistoryInline(episodicCards[0].id);
    }
  }, [isDesktop, heroMode, activePrefRecords, factCards, episodicCards, selectedItemId]);

  const selectItem = useCallback((memId: string, summaryText: string) => {
    if (!memId) return;
    if (!isDesktop && selectedItemId === memId) {
      setSelectedItemId("");
      return;
    }
    setSelectedItemId(memId);
    setSelectedItemText(summaryText);
    void sxjStore.fetchHistoryInline(memId);
  }, [isDesktop, selectedItemId]);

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
      if (resp.ok) await sxjStore.refreshOverview();
    } finally {
      setProfileBusyId("");
    }
  }, [profileBusyId]);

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
        setBarResult({ kind: "remember", answer: "已记住，后台正在抽取并更新画像。" });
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

  const renderEvolutionDetail = (memId: string, inline: boolean) => {
    const entry = memId ? store.historyCache[memId] : null;
    if (!memId) {
      return h("div", { style: { color: "var(--sxj-text-3)", fontSize: "13px", padding: "24px 0" } }, "点击左侧任意一条记忆，查看完整演变过程与原文依据。");
    }
    if (!entry || entry.loading) {
      return h("div", { style: { color: "var(--sxj-text-3)", fontSize: "12.5px", padding: inline ? "6px 0 2px 14px" : "18px 0" } }, "加载演化过程…");
    }
    const versions: any[] = entry.versions || [];
    if (versions.length === 0) {
      return h("div", { style: { color: "var(--sxj-text-3)", fontSize: "12.5px", padding: inline ? "6px 0 2px 14px" : "12px 0" } }, "暂无历史变更记录（初始版本）。");
    }

    // Vertical clean Apple/Linear timeline with connecting rail & version dots
    return h(
      "div",
      {
        style: inline
          ? { marginTop: "8px", marginLeft: "14px", paddingLeft: "12px", borderLeft: "2px solid rgba(229,160,55,0.45)", display: "flex", flexDirection: "column", gap: "8px" }
          : { position: "relative", paddingLeft: "18px", display: "flex", flexDirection: "column", gap: "12px" },
      },
      !inline && versions.length > 1
        ? h("span", {
            style: {
              position: "absolute",
              left: "5px",
              top: "14px",
              bottom: "14px",
              width: "1.5px",
              background: "linear-gradient(180deg, rgba(255,255,255,0.14), rgba(229,160,55,0.55))",
            },
          })
        : null,
      ...versions.map((v: any, idx: number) => {
        const isLast = idx === versions.length - 1;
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
              position: "relative",
              padding: inline ? "4px 0" : "11px 14px",
              borderRadius: inline ? 0 : "10px",
              background: inline ? "transparent" : isLast ? "rgba(229,160,55,0.08)" : "rgba(255,255,255,0.025)",
              border: inline ? "none" : isLast ? "1px solid rgba(229,160,55,0.32)" : "1px solid var(--sxj-hairline)",
            },
          },
          !inline
            ? h("span", {
                style: {
                  position: "absolute",
                  left: "-17px",
                  top: "14px",
                  width: "9px",
                  height: "9px",
                  borderRadius: "999px",
                  background: isLast ? "#e5a037" : "#1b1f27",
                  border: isLast ? "2px solid rgba(229,160,55,0.38)" : "2px solid rgba(255,255,255,0.28)",
                  boxShadow: isLast ? "0 0 0 3px rgba(229,160,55,0.14)" : "none",
                },
              })
            : null,
          h(
            "div",
            { style: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "4px", fontSize: "12px" } },
            h(
              "span",
              { style: { fontWeight: 600, color: isLast ? "#e5a037" : "var(--sxj-text-3)" } },
              `v${v.version ?? idx + 1}${isLast ? " · 当前生效" : " · 历史版本"}`
            ),
            h("span", { className: "sxj-num", style: { fontSize: "11px", color: "var(--sxj-text-3)" } }, formatDue(v.updated_at || v.created_at || v.event_time || "").slice(0, 10))
          ),
          h(
            "div",
            { style: { fontSize: "13.5px", color: isLast ? "var(--sxj-text-1)" : "var(--sxj-text-2)", fontWeight: isLast ? 500 : 400, lineHeight: 1.55 } },
            v.summary || v.content || v.title || ""
          ),
          quotes.length > 0 && !inline
            ? h(
                "div",
                { style: { marginTop: "6px", fontSize: "12px", color: "var(--sxj-text-3)", lineHeight: 1.5 } },
                `原文：「${quotes[0]}」`
              )
            : null
        );
      })
    );
  };

  const pipeLabels =
    barMode === "remember"
      ? ["接收原话", "锚定抽取", "索引同步", "已记住"]
      : ["混合检索", "4090精排", "证据核验", "已完成"];

  return h(
    "div",
    { style: { display: "flex", flexDirection: "column", height: "100%", minHeight: 0, overflow: "hidden" } },

    // ==================== 1. TOP STRIP: Full Flowing Editable 个人画像 (ALL 117 assertions, click any sentence to edit/delete) ====================
    h(
      "div",
      {
        style: {
          flexShrink: 0,
          padding:
            profileState === "collapsed"
              ? isDesktop ? "8px 20px" : "8px 14px"
              : isDesktop ? "10px 20px 12px" : "9px 14px 10px",
          borderBottom: "1px solid var(--sxj-hairline)",
          background: "var(--sxj-floor)",
        },
      },
      h(
        "div",
        { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", flexWrap: "wrap" } },
        h(
          "div",
          { style: { display: "flex", alignItems: "center", gap: "8px", minWidth: 0 } },
          h("span", { style: { fontSize: "13px", fontWeight: 600, color: "var(--sxj-text-1)", letterSpacing: "0.01em" } }, "个人画像"),
          h(
            "span",
            { className: "sxj-num", style: { fontSize: "11.5px", color: "var(--sxj-text-3)" } },
            `${allProfileItems.length} 条（${profileFactCount} 事实 · ${profilePrefCount} 偏好）`
          ),
          isDesktop && profileState !== "collapsed" && !editingChipId
            ? h("span", { style: { fontSize: "11.5px", color: "var(--sxj-text-3)", opacity: 0.78 } }, "· 点击任意句子可修改或删除")
            : null
        ),
        h(
          "div",
          { style: { display: "flex", alignItems: "center", gap: "6px", flexShrink: 0 } },
          profileState !== "collapsed"
            ? h(
                "div",
                { className: "sxj-seg", style: { padding: "1px" } },
                h("button", { className: `sxj-seg-btn ${profileFilter === "all" ? "active" : ""}`, style: { padding: "2px 7px", fontSize: "11.5px" }, onClick: () => setProfileFilter("all") }, "全部"),
                h("button", { className: `sxj-seg-btn ${profileFilter === "semantic" ? "active" : ""}`, style: { padding: "2px 7px", fontSize: "11.5px" }, onClick: () => setProfileFilter("semantic") }, "事实"),
                h("button", { className: `sxj-seg-btn ${profileFilter === "preference" ? "active" : ""}`, style: { padding: "2px 7px", fontSize: "11.5px" }, onClick: () => setProfileFilter("preference") }, "偏好")
              )
            : null,
          profileState !== "collapsed"
            ? h(
                "button",
                {
                  className: "sxj-micro-btn",
                  onClick: () => setProfileState((s: string) => (s === "expanded" ? "compact" : "expanded")),
                },
                profileState === "expanded" ? "收起高度" : "展开全文"
              )
            : null,
          h(
            "button",
            {
              className: "sxj-micro-btn",
              onClick: () => {
                setEditingChipId("");
                setProfileState((s: string) => (s === "collapsed" ? "compact" : "collapsed"));
              },
            },
            profileState === "collapsed" ? "展开 ▼" : "折叠 ▲"
          )
        )
      ),
      profileState !== "collapsed"
        ? h(
            "div",
            { style: { marginTop: "8px" } },
            // Inline edit bar when user clicks any sentence in the portrait
            editingChipId
              ? h(
                  "div",
                  {
                    style: {
                      display: "flex",
                      alignItems: "center",
                      gap: "6px",
                      marginBottom: "8px",
                      padding: "6px 8px",
                      borderRadius: "8px",
                      background: "var(--sxj-surface-1)",
                      border: "1px solid rgba(110,123,242,0.4)",
                    },
                  },
                  h("input", {
                    className: "sxj-input",
                    value: editingChipText,
                    autoFocus: true,
                    onChange: (e: any) => setEditingChipText(e.target.value),
                    onKeyDown: (e: any) => {
                      if (e.key === "Enter") void saveProfileChip(editingChipId);
                      if (e.key === "Escape") setEditingChipId("");
                    },
                    style: { padding: "5px 9px", fontSize: "13px", border: "none", background: "transparent" },
                  }),
                  h(
                    "button",
                    { className: "sxj-btn-primary", style: { padding: "5px 11px", fontSize: "12px" }, disabled: profileBusyId === editingChipId, onClick: () => void saveProfileChip(editingChipId) },
                    "保存"
                  ),
                  h(
                    "button",
                    {
                      className: "sxj-btn-ghost",
                      style: { padding: "5px 9px", fontSize: "12px", color: "#e85d6b", borderColor: "rgba(232,93,107,0.32)" },
                      disabled: profileBusyId === editingChipId,
                      onClick: async () => {
                        await deleteProfileChip(editingChipId);
                        setEditingChipId("");
                      },
                    },
                    "删除"
                  ),
                  h("button", { className: "sxj-btn-ghost", style: { padding: "5px 8px", fontSize: "12px" }, onClick: () => setEditingChipId("") }, "取消")
                )
              : null,
            // Flowing natural-language Chinese portrait prose covering ALL assertions cleanly!
            h(
              "div",
              {
                className: "sxj-bio-prose",
                style: {
                  maxHeight:
                    profileState === "expanded"
                      ? isDesktop ? "288px" : "240px"
                      : "96px",
                },
              },
              visibleProfileItems.length === 0
                ? h("span", { style: { color: "var(--sxj-text-3)" } }, "暂无画像内容，试着在下方记一条关于你的习惯或事实。")
                : visibleProfileItems.map((item, idx) => {
                    const clean = item.text.replace(/[。\s]+$/, "");
                    const punct = /[！？!?]$/.test(clean) ? "" : "。";
                    const isAct = editingChipId === item.id;
                    return h(
                      "span",
                      {
                        key: item.id || idx,
                        className: `sxj-bio-sent ${isAct ? "active" : ""}`,
                        title: item.id ? "点击直接修改或删除这句话" : "",
                        onClick: () => {
                          if (!item.id) return;
                          setEditingChipId(item.id);
                          setEditingChipText(item.text);
                        },
                      },
                      clean + punct
                    );
                  })
            )
          )
        : null
    ),

    // ==================== 2. CENTER HERO CONTENT (DOMINANT ~70% HEIGHT, ZERO NESTED BOXES) ====================
    h(
      "div",
      { style: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", overflow: "hidden", padding: isDesktop ? "14px 20px 10px" : "12px 14px 8px" } },
      // Section header + compact 3-in-1 toggle
      h(
        "div",
        { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px", marginBottom: "10px", flexShrink: 0 } },
        h(
          "div",
          { style: { display: "flex", alignItems: "baseline", gap: "8px", minWidth: 0, whiteSpace: "nowrap" } },
          h(
            "span",
            { style: { fontSize: props.width < 380 ? "14.5px" : "16px", fontWeight: 600, letterSpacing: "-0.01em", whiteSpace: "nowrap" } },
            heroMode === "pref" ? "偏好清单" : heroMode === "fact" ? "事实档案" : "个人经历"
          ),
          h(
            "span",
            { className: "sxj-num", style: { fontSize: "12px", color: "var(--sxj-text-3)", whiteSpace: "nowrap" } },
            heroMode === "pref"
              ? props.width < 380
                ? `${data?.counts?.preferences ?? 0} 条`
                : `${data?.counts?.preferences ?? 0} 条 · ${themes.length} 类`
              : heroMode === "fact"
                ? `${factCards.length} 条`
                : `${episodicCards.length} 条`
          )
        ),
        h(
          "div",
          { className: "sxj-seg" },
          h("button", { className: `sxj-seg-btn ${heroMode === "pref" ? "active" : ""}`, onClick: () => { setHeroMode("pref"); setSelectedItemId(""); } }, "偏好"),
          h("button", { className: `sxj-seg-btn ${heroMode === "fact" ? "active" : ""}`, onClick: () => { setHeroMode("fact"); setSelectedItemId(""); } }, "事实"),
          h("button", { className: `sxj-seg-btn ${heroMode === "episodic" ? "active" : ""}`, onClick: () => { setHeroMode("episodic"); setSelectedItemId(""); } }, "经历")
        )
      ),

      // Single-row sleek category pill strip (only in 偏好 mode — takes 36px, NEVER 5 rows of giant boxes!)
      heroMode === "pref"
        ? h(
            "div",
            {
              style: {
                display: "flex",
                alignItems: "center",
                gap: "7px",
                overflowX: "auto",
                paddingBottom: "10px",
                marginBottom: "8px",
                borderBottom: "1px solid var(--sxj-hairline)",
                flexShrink: 0,
                scrollbarWidth: "none",
              },
            },
            ...themes.map((t, idx) => {
              const pal = THEME_PALETTE[idx % THEME_PALETTE.length];
              const isAct = activeThemeObj?.theme === t.theme;
              return h(
                "button",
                {
                  key: t.theme,
                  className: "sxj-pill",
                  onClick: () => {
                    setSelectedTheme(t.theme);
                    setSelectedItemId("");
                  },
                  style: isAct
                    ? { background: pal.bg, borderColor: pal.border, color: pal.color, fontWeight: 600 }
                    : undefined,
                },
                h("span", { style: { width: "7px", height: "7px", borderRadius: "999px", background: pal.color } }),
                t.theme,
                h("span", { className: "sxj-num", style: { fontSize: "11.5px", opacity: 0.78 } }, String(t.count ?? (t.items || []).length))
              );
            })
          )
        : null,

      // Main Reading + Evolution Split Area
      h(
        "div",
        {
          style: {
            flex: 1,
            minHeight: 0,
            display: "grid",
            gridTemplateColumns: isDesktop ? "minmax(0, 1.35fr) minmax(300px, 0.95fr)" : "1fr",
            gap: isDesktop ? "20px" : "0",
            overflow: "hidden",
          },
        },
        // Left scrollable crisp content list
        h(
          "div",
          { className: "sxj-scroll", style: { paddingRight: isDesktop ? "6px" : "0" } },
          heroMode === "pref"
            ? activePrefRecords.map((rec: any, idx: number) => {
                const memId = rec.memory_ids?.[0] || "";
                const isSel = Boolean(memId && selectedItemId === memId);
                const cachedVers = memId ? store.historyCache[memId]?.versions?.length || 0 : 0;
                return h(
                  "div",
                  {
                    key: memId || idx,
                    className: `sxj-row ${isSel ? "selected" : ""}`,
                    onClick: () => selectItem(memId, rec.summary),
                  },
                  h(
                    "div",
                    { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px" } },
                    h(
                      "span",
                      { style: { fontSize: "14px", color: isSel ? "#ffffff" : "var(--sxj-text-1)", fontWeight: isSel ? 500 : 400 } },
                      rec.summary
                    ),
                    cachedVers > 1
                      ? h(
                          "span",
                          {
                            className: "sxj-num",
                            style: {
                              fontSize: "11px",
                              fontWeight: 600,
                              padding: "1px 7px",
                              borderRadius: "999px",
                              background: "rgba(229,160,55,0.16)",
                              color: "#e5a037",
                              flexShrink: 0,
                            },
                          },
                          `v${cachedVers} 演化`
                        )
                      : memId
                        ? h("span", { style: { fontSize: "11.5px", color: "var(--sxj-text-3)", flexShrink: 0 } }, isSel ? "●" : "›")
                        : null
                  ),
                  !isDesktop && isSel ? renderEvolutionDetail(memId, true) : null
                );
              })
            : heroMode === "fact"
              ? factCards.map((f: any, idx: number) => {
                  const isSel = selectedItemId === f.id;
                  return h(
                    "div",
                    { key: f.id || idx, className: `sxj-row ${isSel ? "selected" : ""}`, onClick: () => selectItem(f.id, f.summary) },
                    h(
                      "div",
                      { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px" } },
                      h("span", { style: { fontSize: "14px" } }, f.summary),
                      f.version >= 2
                        ? h("span", { className: "sxj-num", style: { fontSize: "11px", color: "#e5a037", flexShrink: 0 } }, `v${f.version}`)
                        : null
                    ),
                    !isDesktop && isSel ? renderEvolutionDetail(f.id, true) : null
                  );
                })
              : episodicCards.map((ep: any, idx: number) => {
                  const isSel = selectedItemId === ep.id;
                  return h(
                    "div",
                    { key: ep.id || idx, className: `sxj-row ${isSel ? "selected" : ""}`, onClick: () => selectItem(ep.id, ep.summary) },
                    h(
                      "div",
                      { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "10px" } },
                      h("span", { style: { fontSize: "14px" } }, ep.summary),
                      ep.event_time
                        ? h("span", { className: "sxj-num", style: { fontSize: "11.5px", color: "var(--sxj-text-3)", flexShrink: 0 } }, formatDue(ep.event_time).slice(0, 10))
                        : null
                    ),
                    !isDesktop && isSel ? renderEvolutionDetail(ep.id, true) : null
                  );
                })
        ),

        // Right Dedicated Evolution Inspector on Desktop (always clean, generous whitespace, highlights v1 -> v2 -> v3!)
        isDesktop
          ? h(
              "div",
              {
                className: "sxj-scroll",
                style: {
                  borderLeft: "1px solid var(--sxj-hairline)",
                  paddingLeft: "18px",
                  display: "flex",
                  flexDirection: "column",
                },
              },
              h(
                "div",
                { style: { marginBottom: "10px" } },
                h("div", { style: { fontSize: "11.5px", fontWeight: 600, color: "var(--sxj-text-3)", textTransform: "uppercase", letterSpacing: "0.04em", marginBottom: "4px" } }, "记忆演化轨迹"),
                selectedItemText
                  ? h("div", { style: { fontSize: "14.5px", fontWeight: 600, color: "var(--sxj-text-1)", lineHeight: 1.45 } }, selectedItemText)
                  : null
              ),
              renderEvolutionDetail(selectedItemId, false)
            )
          : null
      )
    ),

    // ==================== 3. STICKY BOTTOM DOCK: 问答与记录 + 可视化处理流 ====================
    h(
      "div",
      {
        style: {
          flexShrink: 0,
          padding: isDesktop ? "10px 20px 14px" : "10px 14px 12px",
          borderTop: "1px solid var(--sxj-hairline)",
          background: "var(--sxj-surface-1)",
        },
      },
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
        h("button", { className: "sxj-btn-primary", disabled: barBusy, onClick: () => void submitBar() }, barBusy ? "处理中" : "发送")
      ),
      pipeStage > 0
        ? h(
            "div",
            { style: { display: "flex", alignItems: "center", gap: "8px", marginTop: "8px", flexWrap: "wrap", fontSize: "12px" } },
            ...pipeLabels.flatMap((lbl, i) => {
              const done = pipeStage >= i + 1;
              const isFinal = i === 3 && pipeStage === 4;
              const step = h(
                "span",
                { key: lbl, style: { color: isFinal ? "#34c38f" : done ? "#c7d2fe" : "var(--sxj-text-3)", fontWeight: done ? 500 : 400 } },
                `${isFinal ? "✓" : "●"} ${lbl}`
              );
              return i < pipeLabels.length - 1
                ? [step, h("span", { key: `l-${i}`, style: { width: "16px", height: "1px", background: done ? "rgba(110,123,242,0.5)" : "var(--sxj-hairline)" } })]
                : [step];
            })
          )
        : null,
      barError ? h("div", { style: { marginTop: "6px", fontSize: "12.5px", color: "#e85d6b" } }, barError) : null,
      barResult
        ? h(
            "div",
            { style: { marginTop: "7px", display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: "12px" } },
            h(
              "div",
              { style: { fontSize: "13.5px", lineHeight: 1.55, flex: 1 } },
              h("div", null, barResult.answer),
              Array.isArray(barResult.citations) && barResult.citations.length > 0
                ? h("div", { style: { fontSize: "12px", color: "var(--sxj-text-3)", marginTop: "3px" } }, `[${barResult.citations[0].handle || "E1"}] ${barResult.citations[0].quote}`)
                : null
            ),
            barResult.kind === "ask"
              ? fbState
                ? h("span", { style: { fontSize: "12px", color: "#34c38f", flexShrink: 0 } }, fbState)
                : h(
                    "div",
                    { style: { display: "flex", gap: "5px", flexShrink: 0 } },
                    h("button", { className: "sxj-btn-ghost", onClick: () => void sendFeedback("up") }, "👍 准确"),
                    h("button", { className: "sxj-btn-ghost", onClick: () => void sendFeedback("down") }, "👎 送飞轮")
                  )
              : null
          )
        : null
    )
  );
}
