/**
 * Shared compactors & text renderers for Suixinji DSH tools and Web UI proxy routes.
 */

import type { AskResponse } from "./client.js";

export interface ContentBlock {
  type: "text";
  text: string;
}

export function compactRememberResult(raw: Record<string, any>): Record<string, any> {
  return {
    status: String(raw?.status || "accepted"),
    note_id: String(raw?.note_id || raw?.id || ""),
    deduplicated: Boolean(raw?.deduplicated),
    space_id: String(raw?.space_id || ""),
  };
}

export function renderRememberResult(value: Record<string, any>): ContentBlock[] {
  const noteId = value.note_id || "";
  const status = value.status || "accepted";
  const dedup = value.deduplicated ? "（命中幂等去重，未重复写入）" : "";
  const lines = [
    `已提交随心记长期记忆写入：status=${status}${noteId ? `, note_id=${noteId}` : ""}${dedup}`,
    "后台 worker 将异步完成抽取、归类与索引更新。",
  ];
  return [{ type: "text", text: lines.join("\n") }];
}

export function compactAskResult(raw: AskResponse & Record<string, any>): Record<string, any> {
  const citations = Array.isArray(raw?.citations)
    ? raw.citations.slice(0, 15).map((c) => ({
        handle: String(c?.handle || c?.note_id || "E"),
        note_id: String(c?.note_id || ""),
        quote: String(c?.quote || "").trim(),
      }))
    : [];
  return {
    status: String(raw?.status || "unknown"),
    answer: String(raw?.answer || ""),
    citations,
    stop_reason: String(raw?.stop_reason || ""),
  };
}

export function renderAskResult(value: Record<string, any>): ContentBlock[] {
  const lines: string[] = [`[状态: ${value.status || "unknown"}]`];
  if (value.answer) {
    lines.push(String(value.answer));
  }
  const citations = Array.isArray(value.citations) ? value.citations : [];
  if (citations.length > 0) {
    lines.push("");
    lines.push("原文引用：");
    for (const c of citations) {
      if (c?.quote) {
        const nid = c.note_id ? ` | note_id=${c.note_id}` : "";
        lines.push(`- [${c.handle || "E"}${nid}] ${c.quote}`);
      }
    }
  }
  return [{ type: "text", text: lines.join("\n") }];
}

export function compactTasksResult(raw: Record<string, any>): Record<string, any> {
  const source: any[] = Array.isArray(raw?.tasks)
    ? raw.tasks
    : Array.isArray(raw?.items)
      ? raw.items
      : [];
  const tasks = source.slice(0, 80).map((item) => {
    const payload = item?.payload && typeof item.payload === "object" ? item.payload : {};
    const qRaw = String(item?.quadrant || payload.quadrant || "");
    const qShort = qRaw.split("_")[0] || qRaw;
    return {
      id: String(item?.memory_id || item?.id || ""),
      title: String(item?.title || item?.summary || item?.content || "").trim(),
      summary: String(item?.summary || item?.content || "").trim(),
      quadrant: qShort,
      quadrant_label: String(payload.quadrant_label || ""),
      task_status: String(item?.task_status || payload.task_status || item?.status || "todo"),
      due_at: String(payload.due_at || item?.due_at || ""),
      is_overdue: Boolean(payload.is_overdue),
      blockers: Array.isArray(payload.blockers) ? payload.blockers.map(String) : [],
      version: Number(item?.current_version ?? item?.version ?? 1),
    };
  });
  return {
    space_id: String(raw?.space_id || ""),
    total: Number(raw?.total ?? tasks.length),
    tasks,
  };
}

export function renderTasksResult(value: Record<string, any>): ContentBlock[] {
  const tasks: any[] = Array.isArray(value.tasks) ? value.tasks : [];
  if (tasks.length === 0) {
    return [{ type: "text", text: "当前筛选条件下没有匹配的待办任务。" }];
  }
  const lines = [`共找到 ${value.total ?? tasks.length} 条任务（展示前 ${tasks.length} 条）：`];
  for (const t of tasks) {
    const label = String(t.quadrant_label || "").trim();
    const qTag = label ? `[${label}]` : t.quadrant ? `[${t.quadrant}]` : "";
    const stTag = t.task_status ? `(${t.task_status})` : "";
    const duePart = t.due_at ? ` | 截止: ${t.due_at}` : "";
    const overdueTag = t.is_overdue ? " [已逾期]" : "";
    const detail = t.summary && t.summary !== t.title ? ` — ${t.summary}` : "";
    const blockerPart =
      Array.isArray(t.blockers) && t.blockers.length > 0 ? ` | 阻塞: ${t.blockers.join("、")}` : "";
    const idTag = t.id ? ` [id=${t.id}]` : "";
    lines.push(`- ${qTag}${stTag}${idTag} ${t.title}${detail}${duePart}${overdueTag}${blockerPart}`);
  }
  return [{ type: "text", text: lines.join("\n") }];
}

export function compactProfileResult(raw: Record<string, any>): Record<string, any> {
  const subject = String(raw?.subject || "user");
  const ptObj = raw?.preference_themes;
  const rawThemes: any[] = Array.isArray(ptObj)
    ? ptObj
    : Array.isArray(ptObj?.themes)
      ? ptObj.themes
      : [];

  const themes = rawThemes.map((t) => {
    const rawItems: any[] = Array.isArray(t?.items) ? t.items : [];
    const detailed = rawItems
      .map((x) => {
        if (typeof x === "string") return { summary: x.trim(), memory_ids: [] as string[], note_ids: [] as string[] };
        return {
          summary: String(x?.summary || x?.content || x?.title || "").trim(),
          memory_ids: Array.isArray(x?.memory_ids) ? x.memory_ids.map(String) : [],
          note_ids: Array.isArray(x?.note_ids) ? x.note_ids.map(String) : [],
        };
      })
      .filter((x) => x.summary);
    return {
      theme: String(t?.theme || t?.name || t?.title || "未分类"),
      count: Number(t?.count ?? detailed.length),
      is_dynamic: Boolean(t?.is_dynamic),
      items: detailed.map((x) => x.summary),
      item_records: detailed,
    };
  });

  const allItems: any[] = Array.isArray(raw?.items) ? raw.items : [];
  const rawPrefs =
    themes.length === 0
      ? allItems
          .filter((x) => x?.memory_type === "preference")
          .slice(0, 80)
          .map((x) => ({
            id: String(x?.memory_id || x?.id || ""),
            summary: String(x?.summary || x?.content || x?.title || "").trim(),
          }))
          .filter((x) => x.summary)
      : [];

  const facts = allItems
    .filter((x) => x?.memory_type === "semantic")
    .slice(0, 80)
    .map((x) => ({
      id: String(x?.memory_id || x?.id || ""),
      title: String(x?.title || "").trim(),
      summary: String(x?.summary || x?.content || x?.title || "").trim(),
      version: Number(x?.current_version ?? x?.version ?? 1),
      event_time: String(x?.event_time || x?.updated_at || ""),
    }))
    .filter((x) => x.summary);

  const rawEpisodics: any[] =
    Array.isArray(raw?.episodic_items) && raw.episodic_items.length > 0
      ? raw.episodic_items
      : allItems.filter((x) => x?.memory_type === "episodic");
  const episodics = rawEpisodics
    .slice(0, 60)
    .map((x) => ({
      id: String(x?.memory_id || x?.id || ""),
      title: String(x?.title || "").trim(),
      summary: String(x?.summary || x?.content || x?.title || "").trim(),
      version: Number(x?.current_version ?? x?.version ?? 1),
      event_time: String(x?.event_time || x?.updated_at || ""),
    }))
    .filter((x) => x.summary);

  const profileItems = allItems
    .slice(0, 200)
    .map((x) => ({
      id: String(x?.memory_id || x?.id || ""),
      memory_type: String(x?.memory_type || "semantic"),
      title: String(x?.title || "").trim(),
      summary: String(x?.summary || x?.content || x?.title || "").trim(),
      version: Number(x?.current_version ?? x?.version ?? 1),
    }))
    .filter((x) => x.summary);

  const conflicts = Array.isArray(raw?.conflicts)
    ? raw.conflicts.slice(0, 10).map((c) => (typeof c === "string" ? c : JSON.stringify(c)))
    : [];

  return {
    space_id: String(raw?.space_id || ""),
    subject,
    summary: String(raw?.summary || ""),
    portrait: raw?.portrait && typeof raw.portrait === "object" ? raw.portrait : null,
    profile_items: profileItems,
    preference_theme_count: themes.length,
    themes,
    preferences: rawPrefs.map((p) => p.summary),
    preference_records: rawPrefs,
    facts: facts.map((f) => f.summary),
    fact_cards: facts,
    episodic_cards: episodics,
    conflicts,
  };
}

export function renderProfileResult(value: Record<string, any>): ContentBlock[] {
  const subject = value.subject || "user";
  const themes: any[] = Array.isArray(value.themes) ? value.themes : [];
  const rawPrefRecs: any[] = Array.isArray(value.preference_records) ? value.preference_records : [];
  const factCards: any[] = Array.isArray(value.fact_cards) ? value.fact_cards : [];
  const conflicts: string[] = Array.isArray(value.conflicts) ? value.conflicts : [];

  const lines: string[] = [`画像主体: ${subject}`];
  const portrait = value.portrait && typeof value.portrait === "object" ? value.portrait : null;
  if (portrait && (portrait.headline || (Array.isArray(portrait.sections) && portrait.sections.length > 0))) {
    lines.push("\n## 人物画像侧写");
    if (portrait.headline) lines.push(`总览：${portrait.headline}`);
    if (Array.isArray(portrait.traits) && portrait.traits.length > 0) {
      lines.push(`核心特质：${portrait.traits.join(" / ")}`);
    }
    for (const sec of portrait.sections || []) {
      if (sec?.label && sec?.content) {
        lines.push(`- **${sec.label}**：${sec.content}`);
      }
    }
  }

  if (themes.length > 0) {
    const totalPref = themes.reduce((acc, t) => acc + Number(t.count || t.items?.length || 0), 0);
    lines.push(`\n## 按主题整理的个人偏好（${themes.length} 个主题，共 ${totalPref} 条）`);
    for (const t of themes) {
      lines.push(`\n### ${t.theme}（${t.count ?? t.items?.length ?? 0} 条）`);
      const recs: any[] = Array.isArray(t.item_records) ? t.item_records : [];
      if (recs.length > 0) {
        for (const r of recs) {
          const mid = r.memory_ids?.[0] ? ` [id=${r.memory_ids[0]}]` : "";
          lines.push(`-${mid} ${r.summary}`);
        }
      } else {
        for (const s of t.items || []) {
          lines.push(`- ${s}`);
        }
      }
    }
  } else if (rawPrefRecs.length > 0) {
    lines.push(`\n## 偏好列表（共 ${rawPrefRecs.length} 条）`);
    for (const p of rawPrefRecs) {
      lines.push(`-${p.id ? ` [id=${p.id}]` : ""} ${p.summary}`);
    }
  }

  if (factCards.length > 0) {
    lines.push(`\n## 稳定事实与经历（展示 ${factCards.length} 条）`);
    for (const f of factCards) {
      lines.push(`-${f.id ? ` [id=${f.id}]` : ""} ${f.summary}`);
    }
  }

  if (conflicts.length > 0) {
    lines.push(`\n## 潜在冲突提示（${conflicts.length} 条）`);
    for (const c of conflicts) {
      lines.push(`- ${c}`);
    }
  }

  if (lines.length === 1) {
    lines.push("暂未查到该主体的结构化画像记录。");
  }
  return [{ type: "text", text: lines.join("\n") }];
}

export function renderNotesListResult(value: Record<string, any>): ContentBlock[] {
  const notes: any[] = Array.isArray(value?.notes) ? value.notes : [];
  if (notes.length === 0) {
    return [{ type: "text", text: "没有找到匹配的原始笔记。" }];
  }
  const lines = [`共找到 ${value.total ?? notes.length} 条原始笔记：`];
  for (const n of notes) {
    const dt = String(n.event_time || n.created_at || "").replace("T", " ").slice(0, 16);
    lines.push(`- [note_id=${n.note_id} | rev=${n.revision ?? 1}${dt ? ` | ${dt}` : ""}] ${n.content}`);
  }
  return [{ type: "text", text: lines.join("\n") }];
}

export function renderBatchTasksResult(value: Record<string, any>): ContentBlock[] {
  const list: any[] = Array.isArray(value?.results) ? value.results : [];
  const lines = [`批量任务更新完成：成功 ${value?.updated ?? 0} / ${value?.total ?? list.length} 条`];
  for (const r of list) {
    if (r.ok) {
      const reason = r.close_reason ? `(${r.close_reason})` : "";
      lines.push(`- ✓ [id=${r.memory_id}] ${r.title || ""} → status=${r.task_status || r.status}${reason} (v${r.version})`);
    } else {
      lines.push(`- ✗ [id=${r.memory_id}] 失败：${r.error || "unknown error"}`);
    }
  }
  return [{ type: "text", text: lines.join("\n") }];
}

export function renderEditMemoryResult(value: Record<string, any>): ContentBlock[] {
  const mem = value?.memory || {};
  const mid = mem.memory_id || mem.id || "";
  const ver = mem.current_version ?? mem.version ?? "";
  return [
    {
      type: "text",
      text: `记忆卡已更新：status=${value?.status || "updated"}${mid ? `, id=${mid}` : ""}${ver ? `, v${ver}` : ""}\n标题：${mem.title || ""}\n内容：${mem.summary || mem.content || ""}`,
    },
  ];
}

export function renderForgetNoteResult(value: Record<string, any>): ContentBlock[] {
  const mids: any[] = Array.isArray(value?.forgotten_memory_ids) ? value.forgotten_memory_ids : [];
  return [
    {
      type: "text",
      text: `原话遗忘已完成：note_id=${value?.note_id || ""}，已级联清理 ${mids.length} 张关联记忆卡${mids.length ? `（${mids.join(", ")}）` : ""}。`,
    },
  ];
}

export function renderCalendarListResult(value: Record<string, any>): ContentBlock[] {
  const items: any[] = Array.isArray(value?.items) ? value.items : [];
  if (items.length === 0) {
    return [{ type: "text", text: "该时间范围内没有日历日程或带截止时间的任务。" }];
  }
  const lines = [`共找到 ${items.length} 条日历日程（热点小时: ${(value?.hot_hours || []).join(", ") || "无"}）：`];
  for (const it of items) {
    const start = String(it.start_at || "").replace("T", " ").slice(0, 16);
    const end = String(it.end_at || "").replace("T", " ").slice(11, 16);
    const src = it.source === "task" ? "任务" : "日程";
    lines.push(`- [${it.quadrant || "Q2"}|${src}|id=${it.id}] ${start}${end ? `-${end}` : ""} ${it.title}${it.status === "done" ? " (已完成)" : ""}`);
  }
  return [{ type: "text", text: lines.join("\n") }];
}
