/* Page 2: "待办" — Fixed-Height 2x2 Quadrants + Smart Elastic Hourly Week/Day Calendar */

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

// Compute Monday 00:00 of the week containing `baseDate` in local/Beijing calendar dates
function getMonday(base: Date): Date {
  const d = new Date(base.getFullYear(), base.getMonth(), base.getDate());
  const day = d.getDay(); // 0=Sun, 1=Mon...
  const diff = day === 0 ? -6 : 1 - day;
  d.setDate(d.getDate() + diff);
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
  const ymd = iso.slice(0, 10);
  const hour = Number(iso.slice(11, 13));
  const hm = iso.slice(11, 16);
  if (Number.isNaN(hour)) return null;
  return { ymd, hour, hm };
}

type ElasticSlot =
  | { kind: "hot"; hour: number }
  | { kind: "quiet"; startHour: number; endHour: number; key: string };

function buildElasticSlots(hotHours: number[], expandedQuietKeys: Record<string, boolean>): ElasticSlot[] {
  const hotSet = new Set<number>(hotHours.length > 0 ? hotHours : [9, 10, 11, 14, 15, 16, 17]);
  const slots: ElasticSlot[] = [];
  let hIdx = 0;
  while (hIdx < 24) {
    if (hotSet.has(hIdx)) {
      slots.push({ kind: "hot", hour: hIdx });
      hIdx += 1;
    } else {
      const start = hIdx;
      while (hIdx < 24 && !hotSet.has(hIdx)) hIdx += 1;
      const end = hIdx;
      const key = `${start}-${end}`;
      if (expandedQuietKeys[key]) {
        for (let hh = start; hh < end; hh += 1) {
          slots.push({ kind: "hot", hour: hh });
        }
      } else {
        slots.push({ kind: "quiet", startHour: start, endHour: end, key });
      }
    }
  }
  return slots;
}

export function TasksCalendarPage(props: { wide?: boolean }) {
  const store = useSxjStore();
  const tasks: any[] = store.overview?.tasks || [];

  // Default week anchored to 2026-12-31 (or current local date)
  const [weekOffset, setWeekOffset] = useState(0);
  const [calMode, setCalMode] = useState("week"); // "week" | "day"
  const [selectedDayIdx, setSelectedDayIdx] = useState(() => {
    const d = new Date().getDay();
    return d === 0 ? 6 : d - 1;
  });
  const [expandedQuiet, setExpandedQuiet] = useState({} as Record<string, boolean>);
  const [busyTaskId, setBusyTaskId] = useState("");

  // Quick-add / edit calendar modal state
  const [modalItem, setModalItem] = useState(null as any);
  const [modalTitle, setModalTitle] = useState("");
  const [modalDate, setModalDate] = useState("");
  const [modalTime, setModalTime] = useState("10:00");
  const [modalQuad, setModalQuad] = useState("Q2");
  const [modalBusy, setModalBusy] = useState(false);

  const todayDate = useMemo(() => new Date(), []);
  const todayYmd = toYmd(todayDate);

  const weekStart = useMemo(() => addDays(getMonday(todayDate), weekOffset * 7), [todayDate, weekOffset]);
  const weekDays = useMemo(() => Array.from({ length: 7 }, (_, i) => addDays(weekStart, i)), [weekStart]);
  const weekEnd = useMemo(() => addDays(weekStart, 7), [weekStart]);

  useEffect(() => {
    void sxjStore.refreshCalendar(toBeijingIsoStart(weekStart), toBeijingIsoStart(weekEnd));
  }, [weekStart, weekEnd]);

  const calData = store.calendar;
  const calItems: any[] = calData?.items || [];
  const hotHours: number[] = calData?.hot_hours || [];

  const visibleDays = useMemo(
    () => (calMode === "day" ? [weekDays[selectedDayIdx] || weekDays[0]] : weekDays),
    [calMode, weekDays, selectedDayIdx]
  );

  const elasticSlots = useMemo(
    () => buildElasticSlots(hotHours, expandedQuiet),
    [hotHours, expandedQuiet]
  );

  // Map items by `${ymd}|${hour}`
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
      if (modalItem?.isNew) {
        await fetch("/api/suixinji/calendar/create", {
          method: "POST",
          credentials: "same-origin",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ title: modalTitle.trim(), start_at: startIso, quadrant: modalQuad }),
        });
      } else if (modalItem?.id) {
        await fetch("/api/suixinji/calendar/update", {
          method: "POST",
          credentials: "same-origin",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ id: modalItem.id, title: modalTitle.trim(), start_at: startIso, quadrant: modalQuad }),
        });
      }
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

  const weekTitle = `${weekDays[0].getMonth() + 1}月${weekDays[0].getDate()}日 - ${weekDays[6].getMonth() + 1}月${weekDays[6].getDate()}日`;

  return h(
    "div",
    {
      className: "sxj-scroll",
      style: {
        display: "flex",
        flexDirection: "column",
        gap: "12px",
        maxWidth: props.wide ? "1220px" : "100%",
        margin: props.wide ? "0 auto" : undefined,
        width: "100%",
      },
    },
    // ==================== 1. TOP ZONE: STRICTLY BOUNDED 2x2 QUADRANTS (~30% height) ====================
    h(
      "div",
      {
        style: {
          display: "grid",
          gridTemplateColumns: props.wide ? "repeat(2, minmax(0, 1fr))" : "1fr",
          gap: "10px",
          flexShrink: 0,
        },
      },
      ...["Q1", "Q2", "Q3", "Q4"].map((q) => {
        const qm = quadrantMeta(q);
        const list = tasks.filter((t) => (t.quadrant || "Q4") === q);
        const overflow = Math.max(0, list.length - 3);
        return h(
          "div",
          {
            key: q,
            className: "sxj-panel",
            style: {
              padding: "10px 12px",
              height: props.wide ? "136px" : "116px", // STRICT FIXED HEIGHT — 3 crisp rows + never crowds calendar!
              display: "flex",
              flexDirection: "column",
            },
          },
          h(
            "div",
            { style: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "6px", flexShrink: 0 } },
            h(
              "span",
              { style: { display: "inline-flex", alignItems: "center", gap: "6px", fontWeight: 600, fontSize: "12.5px" } },
              h("span", { style: { width: "7px", height: "7px", borderRadius: "999px", background: qm.color } }),
              qm.label
            ),
            h(
              "span",
              {
                style: {
                  fontSize: "11px",
                  fontWeight: 700,
                  padding: "0 7px",
                  borderRadius: "999px",
                  background: qm.bg,
                  color: qm.color,
                },
              },
              String(list.length)
            )
          ),
          h(
            "div",
            { style: { flex: 1, overflowY: "auto", display: "flex", flexDirection: "column", gap: "5px", paddingRight: "2px" } },
            ...list.map((t: any, idx: number) => {
              const done = t.task_status === "done";
              return h(
                "div",
                {
                  key: t.id || idx,
                  style: { display: "flex", alignItems: "center", gap: "7px", fontSize: "12.5px", minHeight: "20px" },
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
                      border: `1.5px solid ${done ? "#10b981" : qm.color}`,
                      background: done ? "#10b981" : "transparent",
                      color: "#fff",
                      fontSize: "9px",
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
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                      flex: 1,
                      textDecoration: done ? "line-through" : "none",
                      opacity: done ? 0.55 : 1,
                    },
                  },
                  t.title
                )
              );
            }),
            list.length === 0 ? h("span", { className: "sxj-muted", style: { fontSize: "11.5px" } }, "暂无待办") : null
          ),
          overflow > 0
            ? h("div", { className: "sxj-muted", style: { fontSize: "10.5px", marginTop: "3px", flexShrink: 0 } }, `+${overflow} 滚动查看`)
            : null
        );
      })
    ),

    // ==================== 2. BOTTOM HERO ZONE: SMART ELASTIC WEEK/DAY CALENDAR (~68% height) ====================
    h(
      "div",
      { className: "sxj-panel", style: { flex: "1 0 auto", padding: "12px 14px", display: "flex", flexDirection: "column" } },
      // Calendar toolbar
      h(
        "div",
        { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", marginBottom: "10px", flexWrap: "wrap" } },
        h(
          "div",
          { style: { display: "flex", alignItems: "center", gap: "8px" } },
          h("button", { className: "sxj-btn-ghost", onClick: () => setWeekOffset((w: number) => w - 1) }, "‹"),
          h("span", { style: { fontWeight: 600, fontSize: "13.5px" } }, `本周 ${weekTitle}`),
          h("button", { className: "sxj-btn-ghost", onClick: () => setWeekOffset((w: number) => w + 1) }, "›"),
          weekOffset !== 0
            ? h("button", { className: "sxj-btn-ghost", onClick: () => setWeekOffset(0) }, "回到本周")
            : null
        ),
        h(
          "div",
          { style: { display: "flex", alignItems: "center", gap: "8px" } },
          h(
            "button",
            { className: "sxj-btn-ghost", onClick: () => openCreateModal(todayYmd, 10) },
            "+ 新建日程"
          ),
          h(
            "div",
            { className: "sxj-seg" },
            h("button", { className: `sxj-seg-btn ${calMode === "week" ? "active" : ""}`, onClick: () => setCalMode("week") }, "周历"),
            h("button", { className: `sxj-seg-btn ${calMode === "day" ? "active" : ""}`, onClick: () => setCalMode("day") }, "日历")
          )
        )
      ),

      // Day headers row
      h(
        "div",
        {
          style: {
            display: "grid",
            gridTemplateColumns: `54px repeat(${visibleDays.length}, minmax(0, 1fr))`,
            borderBottom: "1px solid rgba(148,163,184,0.14)",
            paddingBottom: "7px",
            marginBottom: "4px",
          },
        },
        h("div", { className: "sxj-muted", style: { fontSize: "10.5px", alignSelf: "end" } }, "弹性时段"),
        ...visibleDays.map((d, idx) => {
          const ymd = toYmd(d);
          const isToday = ymd === todayYmd;
          const wdIdx = d.getDay() === 0 ? 6 : d.getDay() - 1;
          return h(
            "div",
            {
              key: ymd,
              onClick: () => {
                setSelectedDayIdx(wdIdx);
                if (calMode === "week" && !props.wide) setCalMode("day");
              },
              style: { textAlign: "center", cursor: "pointer" },
            },
            h("div", { className: "sxj-muted", style: { fontSize: "11px" } }, WEEK_DAYS[wdIdx]),
            h(
              "span",
              {
                style: {
                  display: "inline-block",
                  marginTop: "2px",
                  minWidth: "24px",
                  padding: "1px 6px",
                  borderRadius: "7px",
                  fontSize: "12.5px",
                  fontWeight: 700,
                  background: isToday ? "#6366f1" : "transparent",
                  color: isToday ? "#ffffff" : "inherit",
                },
              },
              String(d.getDate())
            )
          );
        })
      ),

      // Elastic Hourly Grid Body
      h(
        "div",
        { style: { display: "flex", flexDirection: "column" } },
        ...elasticSlots.map((slot) => {
          if (slot.kind === "quiet") {
            return h(
              "div",
              {
                key: `q-${slot.key}`,
                onClick: () =>
                  setExpandedQuiet((prev: Record<string, boolean>) => ({ ...prev, [slot.key]: true })),
                style: {
                  display: "grid",
                  gridTemplateColumns: "54px 1fr",
                  alignItems: "center",
                  height: "24px",
                  borderBottom: "1px dashed rgba(148,163,184,0.10)",
                  background: "rgba(148,163,184,0.03)",
                  cursor: "pointer",
                },
              },
              h("div", null),
              h(
                "div",
                { className: "sxj-muted", style: { fontSize: "10.5px", paddingLeft: "6px" } },
                `${pad2(slot.startHour)}:00–${pad2(slot.endHour)}:00 · 空闲时段（点击展开）`
              )
            );
          }

          // Expanded HOT 1-hour row
          return h(
            "div",
            {
              key: `h-${slot.hour}`,
              style: {
                display: "grid",
                gridTemplateColumns: `54px repeat(${visibleDays.length}, minmax(0, 1fr))`,
                minHeight: "48px",
                borderBottom: "1px solid rgba(148,163,184,0.09)",
              },
            },
            h(
              "div",
              { className: "sxj-muted", style: { fontSize: "11px", paddingTop: "6px", paddingRight: "8px", textAlign: "right" } },
              `${pad2(slot.hour)}:00`
            ),
            ...visibleDays.map((d) => {
              const ymd = toYmd(d);
              const cellItems = itemGrid[`${ymd}|${slot.hour}`] || [];
              return h(
                "div",
                {
                  key: `${ymd}-${slot.hour}`,
                  onDoubleClick: () => openCreateModal(ymd, slot.hour),
                  style: {
                    borderLeft: "1px solid rgba(148,163,184,0.08)",
                    padding: "4px 4px",
                    display: "flex",
                    flexDirection: "column",
                    gap: "3px",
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
                      title: `${it._hm} ${it.title}（点击编辑或调整时间）`,
                      style: {
                        padding: "4px 7px",
                        borderRadius: "6px",
                        cursor: "pointer",
                        background: done ? "rgba(16,185,129,0.20)" : qm.color,
                        color: done ? "#a7f3d0" : "#ffffff",
                        fontSize: "11.5px",
                        fontWeight: 600,
                        lineHeight: 1.3,
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                        textDecoration: done ? "line-through" : "none",
                        boxShadow: done ? "none" : "0 2px 8px rgba(0,0,0,0.22)",
                      },
                    },
                    `${it._hm} ${it.title}`
                  );
                })
              );
            })
          );
        })
      )
    ),

    // Quick Create / Edit Calendar Entry Modal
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
            h("div", { style: { fontWeight: 700, fontSize: "14px", marginBottom: "12px" } }, modalItem.isNew ? "新建日历日程" : "编辑日程 / 任务时间"),
            h("input", {
              className: "sxj-input",
              value: modalTitle,
              onChange: (e: any) => setModalTitle(e.target.value),
              placeholder: "日程标题",
              style: { marginBottom: "9px" },
            }),
            h(
              "div",
              { style: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px", marginBottom: "9px" } },
              h("input", { className: "sxj-input", type: "date", value: modalDate, onChange: (e: any) => setModalDate(e.target.value) }),
              h("input", { className: "sxj-input", type: "time", value: modalTime, onChange: (e: any) => setModalTime(e.target.value) })
            ),
            h(
              "div",
              { style: { display: "flex", gap: "6px", marginBottom: "14px" } },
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
                      borderColor: act ? qm.color : undefined,
                      background: act ? qm.bg : undefined,
                      color: act ? qm.color : undefined,
                      fontWeight: act ? 700 : 500,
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
                ? h("button", { className: "sxj-btn-ghost", style: { color: "#f43f5e" }, disabled: modalBusy, onClick: () => void deleteModalItem() }, "删除 / 取消")
                : h("div"),
              h(
                "div",
                { style: { display: "flex", gap: "6px" } },
                h("button", { className: "sxj-btn-ghost", onClick: () => setModalItem(null) }, "关闭"),
                h("button", { className: "sxj-btn-primary", disabled: modalBusy, onClick: () => void saveModal() }, modalBusy ? "保存中…" : "保存")
              )
            )
          )
        )
      : null
  );
}
