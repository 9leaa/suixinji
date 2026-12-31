/* Page 2: "待办" — Container-Aware Compact 2x2 Quadrants + Google/Notion Calendar Style Elastic Weekly Schedule */

import {
  h,
  useState,
  useEffect,
  useCallback,
  useMemo,
  quadrantMeta,
  sxjStore,
  useSxjStore,
} from "./theme-and-store";

const WEEK_DAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];

function pad2(n: number): string {
  return n < 10 ? "0" + n : String(n);
}
function getMonday(base: Date): Date {
  const d = new Date(base.getFullYear(), base.getMonth(), base.getDate());
  const day = d.getDay();
  d.setDate(d.getDate() + (day === 0 ? -6 : 1 - day));
  return d;
}
function addDays(d: Date, n: number): Date {
  const out = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  out.setDate(out.getDate() + n);
  return out;
}
function toYmd(d: Date): string {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}
function toBeijingIsoStart(d: Date): string {
  return `${toYmd(d)}T00:00:00+08:00`;
}
function parseItemDateHour(iso: string): { ymd: string; hour: number; hm: string } | null {
  if (!iso || iso.length < 13) return null;
  const hour = Number(iso.slice(11, 13));
  if (Number.isNaN(hour)) return null;
  return { ymd: iso.slice(0, 10), hour, hm: iso.slice(11, 16) };
}

type ElasticSlot =
  | { kind: "hot"; hour: number }
  | { kind: "quiet"; startHour: number; endHour: number; key: string };

function buildElasticSlots(hotHours: number[], expandedQuietKeys: Record<string, boolean>): ElasticSlot[] {
  const hotSet = new Set<number>(hotHours.length > 0 ? hotHours : [9, 10, 11, 14, 15, 16, 17]);
  const slots: ElasticSlot[] = [];
  let i = 0;
  while (i < 24) {
    if (hotSet.has(i)) {
      slots.push({ kind: "hot", hour: i });
      i += 1;
    } else {
      const start = i;
      while (i < 24 && !hotSet.has(i)) i += 1;
      const key = `${start}-${i}`;
      if (expandedQuietKeys[key]) {
        for (let hh = start; hh < i; hh += 1) slots.push({ kind: "hot", hour: hh });
      } else {
        slots.push({ kind: "quiet", startHour: start, endHour: i, key });
      }
    }
  }
  return slots;
}

export function TasksCalendarPage(props: { width: number }) {
  const store = useSxjStore();
  const isDesktop = props.width >= 760;
  const tasks: any[] = store.overview?.tasks || [];

  const [weekOffset, setWeekOffset] = useState(0);
  const [calMode, setCalMode] = useState(isDesktop ? "week" : "day");
  const [narrowQuad, setNarrowQuad] = useState("Q1");
  const [selectedDayIdx, setSelectedDayIdx] = useState(() => {
    const d = new Date().getDay();
    return d === 0 ? 6 : d - 1;
  });
  const [expandedQuiet, setExpandedQuiet] = useState({} as Record<string, boolean>);
  const [busyTaskId, setBusyTaskId] = useState("");

  // Quick-create / edit modal
  const [modalItem, setModalItem] = useState(null as any);
  const [modalTitle, setModalTitle] = useState("");
  const [modalDate, setModalDate] = useState("");
  const [modalTime, setModalTime] = useState("10:00");
  const [modalQuad, setModalQuad] = useState("Q2");
  const [modalBusy, setModalBusy] = useState(false);

  // Sync default calendar view mode smoothly when crossing desktop/narrow boundary
  const prevDesktop = useMemo(() => ({ val: isDesktop }), []);
  useEffect(() => {
    if (prevDesktop.val !== isDesktop) {
      prevDesktop.val = isDesktop;
      setCalMode(isDesktop ? "week" : "day");
    }
  }, [isDesktop, prevDesktop]);

  const todayDate = useMemo(() => new Date(), []);
  const todayYmd = toYmd(todayDate);
  const weekStart = useMemo(() => addDays(getMonday(todayDate), weekOffset * 7), [todayDate, weekOffset]);
  const weekDays = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(weekStart, i)), [weekStart]);
  const weekEnd = useMemo(() => addDays(weekStart, 7), [weekStart]);

  useEffect(() => {
    void sxjStore.refreshCalendar(toBeijingIsoStart(weekStart), toBeijingIsoStart(weekEnd));
  }, [weekStart, weekEnd]);

  const calItems: any[] = store.calendar?.items || [];
  const hotHours: number[] = store.calendar?.hot_hours || [];
  const visibleDays = useMemo(
    () => (calMode === "day" ? [weekDays[selectedDayIdx] || weekDays[0]] : weekDays),
    [calMode, weekDays, selectedDayIdx]
  );
  const elasticSlots = useMemo(() => buildElasticSlots(hotHours, expandedQuiet), [hotHours, expandedQuiet]);

  const itemGrid = useMemo(() => {
    const map: Record<string, any[]> = {};
    for (const it of calItems) {
      const p = parseItemDateHour(it.start_at);
      if (!p) continue;
      const k = `${p.ymd}|${p.hour}`;
      if (!map[k]) map[k] = [];
      map[k].push({ ...it, _hm: p.hm });
    }
    return map;
  }, [calItems]);

  const toggleTaskDone = useCallback(async (t: any) => {
    if (!t?.id || busyTaskId) return;
    setBusyTaskId(t.id);
    try {
      const action = t.task_status === "done" ? "reopen_task" : "complete_task";
      const resp = await fetch("/api/suixinji/tasks/batch", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ updates: [{ memory_id: t.id, action }] }),
      });
      if (resp.ok) {
        await Promise.all([
          sxjStore.refreshOverview(),
          sxjStore.refreshCalendar(toBeijingIsoStart(weekStart), toBeijingIsoStart(weekEnd)),
        ]);
      }
    } finally {
      setBusyTaskId("");
    }
  }, [busyTaskId, weekStart, weekEnd]);

  const openCreateModal = (ymd: string, hour: number) => {
    setModalItem({ isNew: true });
    setModalTitle("");
    setModalDate(ymd);
    setModalTime(`${pad2(hour)}:00`);
    setModalQuad("Q2");
  };
  const openEditModal = (it: any) => {
    const p = parseItemDateHour(it.start_at);
    setModalItem({ ...it, isNew: false });
    setModalTitle(it.title || "");
    setModalDate(p?.ymd || todayYmd);
    setModalTime(p?.hm || "10:00");
    setModalQuad(it.quadrant || "Q2");
  };

  const saveModal = async () => {
    if (!modalTitle.trim() || !modalDate || modalBusy) return;
    setModalBusy(true);
    try {
      const startIso = `${modalDate}T${modalTime.length === 5 ? modalTime : "10:00"}:00+08:00`;
      const url = modalItem?.isNew ? "/api/suixinji/calendar/create" : "/api/suixinji/calendar/update";
      const body = modalItem?.isNew
        ? { title: modalTitle.trim(), start_at: startIso, quadrant: modalQuad }
        : { id: modalItem.id, title: modalTitle.trim(), start_at: startIso, quadrant: modalQuad };
      await fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
      });
      setModalItem(null);
      await Promise.all([
        sxjStore.refreshOverview(),
        sxjStore.refreshCalendar(toBeijingIsoStart(weekStart), toBeijingIsoStart(weekEnd)),
      ]);
    } finally {
      setModalBusy(false);
    }
  };

  const deleteModalItem = async () => {
    if (!modalItem?.id || modalBusy) return;
    setModalBusy(true);
    try {
      await fetch("/api/suixinji/calendar/delete", {
        method: "POST",
        credentials: "same-origin",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ id: modalItem.id }),
      });
      setModalItem(null);
      await Promise.all([
        sxjStore.refreshOverview(),
        sxjStore.refreshCalendar(toBeijingIsoStart(weekStart), toBeijingIsoStart(weekEnd)),
      ]);
    } finally {
      setModalBusy(false);
    }
  };

  const renderQuadList = (q: string, heightPx: number) => {
    const qm = quadrantMeta(q);
    const list = tasks.filter((t) => (t.quadrant || "Q4") === q);
    return h(
      "div",
      {
        key: q,
        style: {
          height: `${heightPx}px`,
          display: "flex",
          flexDirection: "column",
          padding: "7px 12px 6px",
          background: "var(--sxj-surface-1)",
          overflow: "hidden",
        },
      },
      h(
        "div",
        { style: { display: "flex", alignItems: "center", justifyContent: "space-between", height: "20px", marginBottom: "5px", flexShrink: 0 } },
        h(
          "span",
          { style: { display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "12.5px", fontWeight: 600, color: "var(--sxj-text-1)" } },
          h("span", { style: { width: "7px", height: "7px", borderRadius: "999px", background: qm.color } }),
          qm.label
        ),
        h(
          "span",
          { className: "sxj-num", style: { fontSize: "11.5px", fontWeight: 600, color: qm.color } },
          `${list.length}`
        )
      ),
      h(
        "div",
        { className: "sxj-scroll", style: { display: "flex", flexDirection: "column", gap: "3px", paddingRight: "4px" } },
        ...list.map((t: any, idx: number) => {
          const done = t.task_status === "done";
          return h(
            "div",
            {
              key: t.id || idx,
              style: { display: "flex", alignItems: "center", gap: "8px", height: "21px", flexShrink: 0, fontSize: "13px", lineHeight: "21px" },
            },
            h(
              "button",
              {
                type: "button",
                disabled: busyTaskId === t.id,
                onClick: () => void toggleTaskDone(t),
                style: {
                  width: "14px",
                  height: "14px",
                  borderRadius: "999px",
                  flexShrink: 0,
                  border: `1.5px solid ${done ? "#34c38f" : qm.color}`,
                  background: done ? "#34c38f" : "transparent",
                  color: "#0c0e12",
                  fontSize: "9.5px",
                  fontWeight: 800,
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  cursor: "pointer",
                  padding: 0,
                },
              },
              done ? "✓" : ""
            ),
            h(
              "span",
              {
                style: {
                  flex: 1,
                  overflow: "hidden",
                  textOverflow: "ellipsis",
                  whiteSpace: "nowrap",
                  color: done ? "var(--sxj-text-3)" : "var(--sxj-text-1)",
                  textDecoration: done ? "line-through" : "none",
                },
              },
              t.title
            )
          );
        }),
        list.length === 0 ? h("div", { style: { fontSize: "12px", color: "var(--sxj-text-3)" } }, "暂无待办") : null
      )
    );
  };

  const weekTitle = `${weekDays[0].getMonth() + 1}月${weekDays[0].getDate()}日 – ${weekDays[6].getMonth() + 1}月${weekDays[6].getDate()}日`;

  return h(
    "div",
    { style: { display: "flex", flexDirection: "column", height: "100%", minHeight: 0, overflow: "hidden" } },

    // ==================== 1. TOP BOUNDED QUADRANTS (STRICTLY <= 220px ON DESKTOP, <= 165px ON NARROW!) ====================
    isDesktop
      ? h(
          "div",
          {
            style: {
              flexShrink: 0,
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              gap: "1px",
              background: "var(--sxj-hairline)",
              borderBottom: "1px solid var(--sxj-hairline-strong)",
            },
          },
          renderQuadList("Q1", 108),
          renderQuadList("Q2", 108),
          renderQuadList("Q3", 108),
          renderQuadList("Q4", 108)
        )
      : h(
          "div",
          { style: { flexShrink: 0, borderBottom: "1px solid var(--sxj-hairline-strong)", background: "var(--sxj-surface-1)" } },
          h(
            "div",
            { style: { display: "flex", gap: "4px", padding: "8px 12px 2px", overflowX: "auto" } },
            ...["Q1", "Q2", "Q3", "Q4"].map((q) => {
              const qm = quadrantMeta(q);
              const cnt = tasks.filter((t) => (t.quadrant || "Q4") === q).length;
              const act = narrowQuad === q;
              return h(
                "button",
                {
                  key: q,
                  className: "sxj-pill",
                  onClick: () => setNarrowQuad(q),
                  style: {
                    padding: "3px 9px",
                    fontSize: "12px",
                    ...(act ? { background: qm.bg, borderColor: qm.border, color: qm.color, fontWeight: 600 } : {}),
                  },
                },
                `${q} `,
                h("span", { className: "sxj-num" }, String(cnt))
              );
            })
          ),
          renderQuadList(narrowQuad, 108)
        ),

    // ==================== 2. BOTTOM HERO: SMART ELASTIC WEEKLY / DAILY CALENDAR (ABOVE THE FOLD!) ====================
    h(
      "div",
      { style: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column", overflow: "hidden", background: "var(--sxj-floor)" } },
      // Calendar header bar (Google/Notion Calendar minimal style)
      h(
        "div",
        {
          style: {
            flexShrink: 0,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "8px",
            padding: isDesktop ? "10px 18px 8px" : "8px 12px 6px",
          },
        },
        h(
          "div",
          { style: { display: "flex", alignItems: "center", gap: "8px" } },
          h("button", { className: "sxj-btn-ghost", onClick: () => setWeekOffset((w: number) => w - 1) }, "‹"),
          h("span", { style: { fontSize: isDesktop ? "15px" : "13.5px", fontWeight: 600, letterSpacing: "-0.01em" } }, weekTitle),
          h("button", { className: "sxj-btn-ghost", onClick: () => setWeekOffset((w: number) => w + 1) }, "›"),
          weekOffset !== 0 ? h("button", { className: "sxj-btn-ghost", onClick: () => setWeekOffset(0) }, "今天") : null
        ),
        h(
          "div",
          { style: { display: "flex", alignItems: "center", gap: "8px" } },
          h("button", { className: "sxj-btn-ghost", onClick: () => openCreateModal(todayYmd, 10) }, "+ 日程"),
          h(
            "div",
            { className: "sxj-seg" },
            h("button", { className: `sxj-seg-btn ${calMode === "week" ? "active" : ""}`, onClick: () => setCalMode("week") }, "周历"),
            h("button", { className: `sxj-seg-btn ${calMode === "day" ? "active" : ""}`, onClick: () => setCalMode("day") }, "日历")
          )
        )
      ),

      // Day strip header: full 7-day columns in week mode; clean single selector strip (no duplicate date!) in day mode
      calMode === "week"
        ? h(
            "div",
            {
              style: {
                flexShrink: 0,
                display: "grid",
                gridTemplateColumns: `56px repeat(${visibleDays.length}, minmax(0, 1fr))`,
                padding: isDesktop ? "0 18px 8px" : "0 10px 6px",
                borderBottom: "1px solid var(--sxj-hairline)",
              },
            },
            h("div", { style: { fontSize: "11px", color: "var(--sxj-text-3)", alignSelf: "end", textAlign: "right", paddingRight: "10px" } }, "GMT+8"),
            ...visibleDays.map((d) => {
              const ymd = toYmd(d);
              const isToday = ymd === todayYmd;
              const wd = d.getDay() === 0 ? 6 : d.getDay() - 1;
              return h(
                "div",
                {
                  key: ymd,
                  onClick: () => {
                    setSelectedDayIdx(wd);
                    if (!isDesktop) setCalMode("day");
                  },
                  style: { textAlign: "center", cursor: "pointer" },
                },
                h("div", { style: { fontSize: "11.5px", color: isToday ? "#818cf8" : "var(--sxj-text-3)", fontWeight: 500 } }, WEEK_DAYS[wd]),
                h(
                  "span",
                  {
                    className: "sxj-num",
                    style: {
                      display: "inline-flex",
                      alignItems: "center",
                      justifyContent: "center",
                      width: "26px",
                      height: "26px",
                      marginTop: "2px",
                      borderRadius: "999px",
                      fontSize: "13px",
                      fontWeight: 600,
                      background: isToday ? "#5b6af0" : "transparent",
                      color: isToday ? "#ffffff" : "var(--sxj-text-1)",
                    },
                  },
                  String(d.getDate())
                )
              );
            })
          )
        : h(
            "div",
            {
              style: {
                flexShrink: 0,
                display: "flex",
                alignItems: "center",
                gap: "5px",
                padding: isDesktop ? "4px 18px 8px" : "4px 10px 8px",
                borderBottom: "1px solid var(--sxj-hairline)",
                overflowX: "auto",
                scrollbarWidth: "none",
              },
            },
            h("span", { style: { fontSize: "11px", color: "var(--sxj-text-3)", width: "46px", textAlign: "right", paddingRight: "4px", flexShrink: 0 } }, "GMT+8"),
            ...weekDays.map((d, idx) => {
              const isToday = toYmd(d) === todayYmd;
              const act = selectedDayIdx === idx;
              return h(
                "button",
                {
                  key: toYmd(d),
                  className: "sxj-pill",
                  onClick: () => setSelectedDayIdx(idx),
                  style: {
                    padding: "3px 9px",
                    fontSize: "12px",
                    ...(act
                      ? { background: isToday ? "#5b6af0" : "rgba(110,123,242,0.22)", borderColor: isToday ? "#5b6af0" : "rgba(110,123,242,0.5)", color: "#ffffff", fontWeight: 600 }
                      : isToday
                        ? { borderColor: "rgba(110,123,242,0.35)", color: "#a5b4fc" }
                        : {}),
                  },
                },
                `${WEEK_DAYS[idx]} ${d.getDate()}`
              );
            })
          ),

      // Scrollable Elastic Hourly Grid
      h(
        "div",
        { className: "sxj-scroll", style: { padding: isDesktop ? "0 18px 18px" : "0 10px 14px" } },
        ...elasticSlots.map((slot) => {
          if (slot.kind === "quiet") {
            return h(
              "div",
              {
                key: `q-${slot.key}`,
                onClick: () => setExpandedQuiet((prev: Record<string, boolean>) => ({ ...prev, [slot.key]: true })),
                style: {
                  display: "grid",
                  gridTemplateColumns: "56px 1fr",
                  alignItems: "center",
                  height: "24px",
                  borderBottom: "1px dashed rgba(255,255,255,0.05)",
                  background: "rgba(255,255,255,0.015)",
                  cursor: "pointer",
                },
              },
              h("div", null),
              h(
                "div",
                { className: "sxj-num", style: { fontSize: "11px", color: "var(--sxj-text-3)", paddingLeft: "8px" } },
                `${pad2(slot.startHour)}:00–${pad2(slot.endHour)}:00 · 空闲（点击展开）`
              )
            );
          }

          return h(
            "div",
            {
              key: `h-${slot.hour}`,
              style: {
                display: "grid",
                gridTemplateColumns: `56px repeat(${visibleDays.length}, minmax(0, 1fr))`,
                minHeight: "54px",
                borderBottom: "1px solid rgba(255,255,255,0.05)",
              },
            },
            h(
              "div",
              { className: "sxj-num", style: { fontSize: "11.5px", color: "var(--sxj-text-3)", paddingTop: "7px", paddingRight: "10px", textAlign: "right" } },
              `${pad2(slot.hour)}:00`
            ),
            ...visibleDays.map((d) => {
              const ymd = toYmd(d);
              const isToday = ymd === todayYmd;
              const cellItems = itemGrid[`${ymd}|${slot.hour}`] || [];
              return h(
                "div",
                {
                  key: `${ymd}-${slot.hour}`,
                  onDoubleClick: () => openCreateModal(ymd, slot.hour),
                  style: {
                    borderLeft: "1px solid rgba(255,255,255,0.05)",
                    background: isToday && calMode === "week" ? "rgba(110,123,242,0.032)" : "transparent",
                    padding: "4px 4px",
                    display: "flex",
                    flexDirection: "column",
                    gap: "4px",
                    minWidth: 0,
                  },
                },
                ...cellItems.map((it: any) => {
                  const qm = quadrantMeta(it.quadrant || "Q2");
                  const done = it.status === "done";
                  return h(
                    "div",
                    {
                      key: it.id,
                      onClick: () => openEditModal(it),
                      title: `${it._hm} ${it.title}（点击修改时间或状态）`,
                      style: {
                        padding: "4px 7px",
                        borderRadius: "7px",
                        cursor: "pointer",
                        background: done ? "rgba(52,195,143,0.12)" : qm.bg,
                        borderLeft: `3px solid ${done ? "#34c38f" : qm.color}`,
                        color: done ? "#a7f3d0" : "var(--sxj-text-1)",
                        fontSize: "12px",
                        lineHeight: 1.32,
                        textDecoration: done ? "line-through" : "none",
                        opacity: done ? 0.72 : 1,
                      },
                    },
                    h("div", { className: "sxj-num", style: { fontSize: "10.5px", color: done ? "#34c38f" : qm.color, fontWeight: 600 } }, it._hm),
                    h(
                      "div",
                      {
                        style: {
                          fontWeight: 500,
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          display: "-webkit-box",
                          WebkitLineClamp: 2,
                          WebkitBoxOrient: "vertical",
                        },
                      },
                      it.title
                    )
                  );
                })
              );
            })
          );
        })
      )
    ),

    // Quick Create / Edit Modal
    modalItem
      ? h(
          "div",
          {
            className: "sxj-modal-backdrop",
            onClick: (e: any) => {
              if (e.target === e.currentTarget) setModalItem(null);
            },
          },
          h(
            "div",
            { className: "sxj-modal", style: { maxWidth: "420px" } },
            h("div", { style: { fontWeight: 600, fontSize: "15px", marginBottom: "14px" } }, modalItem.isNew ? "新建日程" : "修改日程 / 任务时间"),
            h("input", {
              className: "sxj-input",
              value: modalTitle,
              onChange: (e: any) => setModalTitle(e.target.value),
              placeholder: "日程标题",
              style: { marginBottom: "10px" },
            }),
            h(
              "div",
              { style: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px", marginBottom: "10px" } },
              h("input", { className: "sxj-input", type: "date", value: modalDate, onChange: (e: any) => setModalDate(e.target.value) }),
              h("input", { className: "sxj-input", type: "time", value: modalTime, onChange: (e: any) => setModalTime(e.target.value) })
            ),
            h(
              "div",
              { style: { display: "flex", gap: "6px", marginBottom: "16px" } },
              ...["Q1", "Q2", "Q3", "Q4"].map((q) => {
                const qm = quadrantMeta(q);
                const act = modalQuad === q;
                return h(
                  "button",
                  {
                    key: q,
                    className: "sxj-btn-ghost",
                    onClick: () => setModalQuad(q),
                    style: {
                      flex: 1,
                      ...(act ? { borderColor: qm.color, background: qm.bg, color: qm.color, fontWeight: 600 } : {}),
                    },
                  },
                  q
                );
              })
            ),
            h(
              "div",
              { style: { display: "flex", justifyContent: "space-between", gap: "8px" } },
              !modalItem.isNew
                ? h("button", { className: "sxj-btn-ghost", style: { color: "#e85d6b" }, disabled: modalBusy, onClick: () => void deleteModalItem() }, "删除 / 取消")
                : h("div"),
              h(
                "div",
                { style: { display: "flex", gap: "8px" } },
                h("button", { className: "sxj-btn-ghost", onClick: () => setModalItem(null) }, "取消"),
                h("button", { className: "sxj-btn-primary", disabled: modalBusy, onClick: () => void saveModal() }, modalBusy ? "保存中" : "保存")
              )
            )
          )
        )
      : null
  );
}
