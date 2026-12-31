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
      if (c?.quote) lines.push(`- [${c.handle || "E"}] ${c.quote}`);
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
    lines.push(`- ${qTag}${stTag} ${t.title}${detail}${duePart}${overdueTag}${blockerPart}`);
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
    const summaries = rawItems
      .map((x) => (typeof x === "string" ? x : String(x?.summary || x?.content || x?.title || "")).trim())
      .filter(Boolean);
    return {
      theme: String(t?.theme || t?.name || t?.title || "未分类"),
      count: Number(t?.count ?? summaries.length),
      is_dynamic: Boolean(t?.is_dynamic),
      items: summaries,
    };
  });

  const allItems: any[] = Array.isArray(raw?.items) ? raw.items : [];
  const rawPrefs =
    themes.length === 0
      ? allItems
          .filter((x) => x?.memory_type === "preference")
          .slice(0, 80)
          .map((x) => String(x?.summary || x?.content || x?.title || "").trim())
          .filter(Boolean)
      : [];

  const facts = allItems
    .filter((x) => x?.memory_type !== "preference")
    .slice(0, 60)
    .map((x) => ({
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
    preference_theme_count: themes.length,
    themes,
    preferences: rawPrefs,
    facts: facts.map((f) => f.summary),
    fact_cards: facts,
    conflicts,
  };
}

export function renderProfileResult(value: Record<string, any>): ContentBlock[] {
  const subject = value.subject || "user";
  const themes: any[] = Array.isArray(value.themes) ? value.themes : [];
  const rawPrefs: string[] = Array.isArray(value.preferences) ? value.preferences : [];
  const facts: string[] = Array.isArray(value.facts) ? value.facts : [];
  const conflicts: string[] = Array.isArray(value.conflicts) ? value.conflicts : [];

  const lines: string[] = [`画像主体: ${subject}`];

  if (themes.length > 0) {
    const totalPref = themes.reduce((acc, t) => acc + Number(t.count || t.items?.length || 0), 0);
    lines.push(`\n## 按主题整理的个人偏好（${themes.length} 个主题，共 ${totalPref} 条）`);
    for (const t of themes) {
      lines.push(`\n### ${t.theme}（${t.count ?? t.items?.length ?? 0} 条）`);
      for (const s of t.items || []) {
        lines.push(`- ${s}`);
      }
    }
  } else if (rawPrefs.length > 0) {
    lines.push(`\n## 偏好列表（共 ${rawPrefs.length} 条）`);
    for (const p of rawPrefs) {
      lines.push(`- ${p}`);
    }
  }

  if (facts.length > 0) {
    lines.push(`\n## 稳定事实与经历（展示 ${facts.length} 条）`);
    for (const f of facts) {
      lines.push(`- ${f}`);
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
