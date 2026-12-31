/**
 * DeepSeek Harness (DSH / Cordis 4) thin memory plugin for Suixinji.
 *
 * Verified against DeepSeek Harness 0.4.x host contracts:
 * - Cordis 4 `inject = { tools: true, systemPrompt: false }`
 * - `ctx.tools.register(tool: ToolDefinition)` with mandatory `output: { schema, render }`
 * - `ctx.systemPrompt.section(...)` for static tool usage guidance
 * - `ctx.systemPrompt.context(...)` (`interpolate: false`) for dynamic cached memory context
 */

import { SuixinjiMemoryClient, type AskResponse, type SuixinjiPluginConfig } from "./client.js";

export type { SuixinjiPluginConfig } from "./client.js";
export { SuixinjiMemoryClient } from "./client.js";

interface ContentBlock {
  type: "text";
  text: string;
}

interface ToolOutputDefinition<TArgs = Record<string, any>, TValue = Record<string, any>> {
  schema: Record<string, unknown>;
  render: (args: TArgs, value: TValue) => ContentBlock[];
}

interface ToolDefinition<TArgs = Record<string, any>, TValue = Record<string, any>> {
  name: string;
  description: string;
  parameters: Record<string, unknown>;
  output: ToolOutputDefinition<TArgs, TValue>;
  execute: (args: TArgs, exec?: unknown) => Promise<TValue>;
}

interface CordisLikeContext {
  tools?: {
    register?: (tool: ToolDefinition) => (() => void) | void;
  };
  systemPrompt?: {
    section?: (spec: { name: string; order?: number; text: string }) => (() => void) | void;
    context?: (spec: {
      name: string;
      order?: number;
      interpolate?: boolean;
      text: string | ((ctx?: unknown) => string);
    }) => (() => void) | void;
  };
  on?: (event: string, listener: (payload: any) => void | Promise<void>) => void;
  logger?: { info?: (...args: any[]) => void; warn?: (...args: any[]) => void };
}

export const name = "suixinji-memory";
// Cordis 4 inject map: true = required service, false = optional service.
export const inject = {
  tools: true,
  systemPrompt: false,
};

function compactRememberResult(raw: Record<string, any>): Record<string, any> {
  return {
    status: String(raw?.status || "accepted"),
    note_id: String(raw?.note_id || raw?.id || ""),
    deduplicated: Boolean(raw?.deduplicated),
    space_id: String(raw?.space_id || ""),
  };
}

function renderRememberResult(value: Record<string, any>): ContentBlock[] {
  const noteId = value.note_id || "";
  const status = value.status || "accepted";
  const dedup = value.deduplicated ? "（命中幂等去重，未重复写入）" : "";
  const lines = [
    `已提交随心记长期记忆写入：status=${status}${noteId ? `, note_id=${noteId}` : ""}${dedup}`,
    "后台 worker 将异步完成抽取、归类与索引更新。",
  ];
  return [{ type: "text", text: lines.join("\n") }];
}

function compactAskResult(raw: AskResponse & Record<string, any>): Record<string, any> {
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

function renderAskResult(value: Record<string, any>): ContentBlock[] {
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

function compactTasksResult(raw: Record<string, any>): Record<string, any> {
  const source: any[] = Array.isArray(raw?.tasks)
    ? raw.tasks
    : Array.isArray(raw?.items)
      ? raw.items
      : [];
  const tasks = source.slice(0, 50).map((item) => {
    const payload = item?.payload && typeof item.payload === "object" ? item.payload : {};
    const qRaw = String(item?.quadrant || payload.quadrant || "");
    const qShort = qRaw.split("_")[0] || qRaw;
    return {
      title: String(item?.title || item?.summary || item?.content || "").trim(),
      summary: String(item?.summary || item?.content || "").trim(),
      quadrant: qShort,
      quadrant_label: String(payload.quadrant_label || ""),
      task_status: String(item?.task_status || payload.task_status || item?.status || "todo"),
      due_at: String(payload.due_at || item?.due_at || ""),
      is_overdue: Boolean(payload.is_overdue),
      blockers: Array.isArray(payload.blockers) ? payload.blockers.map(String) : [],
    };
  });
  return {
    space_id: String(raw?.space_id || ""),
    total: Number(raw?.total ?? tasks.length),
    tasks,
  };
}

function renderTasksResult(value: Record<string, any>): ContentBlock[] {
  const tasks: any[] = Array.isArray(value.tasks) ? value.tasks : [];
  if (tasks.length === 0) {
    return [{ type: "text", text: "当前筛选条件下没有匹配的待办任务。" }];
  }
  const lines = [`共找到 ${value.total ?? tasks.length} 条任务（展示前 ${tasks.length} 条）：`];
  for (const t of tasks) {
    const label = String(t.quadrant_label || "").trim();
    const qTag = label
      ? `[${label}]`
      : t.quadrant
        ? `[${t.quadrant}]`
        : "";
    const stTag = t.task_status ? `(${t.task_status})` : "";
    const duePart = t.due_at ? ` | 截止: ${t.due_at}` : "";
    const overdueTag = t.is_overdue ? " [已逾期]" : "";
    const detail = t.summary && t.summary !== t.title ? ` — ${t.summary}` : "";
    const blockerPart = Array.isArray(t.blockers) && t.blockers.length > 0 ? ` | 阻塞: ${t.blockers.join("、")}` : "";
    lines.push(`- ${qTag}${stTag} ${t.title}${detail}${duePart}${overdueTag}${blockerPart}`);
  }
  return [{ type: "text", text: lines.join("\n") }];
}

function compactProfileResult(raw: Record<string, any>): Record<string, any> {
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
    .slice(0, 50)
    .map((x) => String(x?.summary || x?.content || x?.title || "").trim())
    .filter(Boolean);

  const conflicts = Array.isArray(raw?.conflicts)
    ? raw.conflicts.slice(0, 10).map((c) => (typeof c === "string" ? c : JSON.stringify(c)))
    : [];

  return {
    space_id: String(raw?.space_id || ""),
    subject,
    preference_theme_count: themes.length,
    themes,
    preferences: rawPrefs,
    facts,
    conflicts,
  };
}

function renderProfileResult(value: Record<string, any>): ContentBlock[] {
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

export function apply(ctx: CordisLikeContext, config: SuixinjiPluginConfig): void {
  if (!config?.endpoint || !config?.apiKey) {
    ctx.logger?.warn?.("[suixinji-memory] Missing endpoint or apiKey in plugin config; plugin inactive.");
    return;
  }

  const client = new SuixinjiMemoryClient(config);

  // Prime prompt context cache in background on plugin startup.
  if (config.injectPrompt !== false) {
    client.getCachedPromptContext();
  }

  // 1. Register 4 active memory tools using DSH 0.4 ToolDefinition contract.
  if (typeof ctx.tools?.register === "function") {
    ctx.tools.register({
      name: "suixinji_remember",
      description:
        "将用户明确陈述的个人偏好、偏好变化、重要事实经历、约定或带截止时间的待办写入随心记长期记忆库（异步提取，不阻塞对话）。",
      parameters: {
        type: "object",
        properties: {
          content: {
            type: "string",
            description: "尽量保留用户原话，包含主体、时间、条件或限制",
          },
          event_time: {
            type: "string",
            description: "可选 ISO-8601 发生时间，缺省按当前时间",
          },
        },
        required: ["content"],
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => renderRememberResult(value),
      },
      async execute(args) {
        const content = String(args?.content || "").trim();
        const eventTime = args?.event_time ? String(args.event_time) : "";
        const raw = await client.remember(content, { eventTime });
        return compactRememberResult(raw);
      },
    });

    ctx.tools.register({
      name: "suixinji_recall",
      description:
        "高精度检索用户的个人长期记忆（具体事实、过往经历、历史演变、带条件偏好或待办细节），返回带原文引用的可靠结论；库中无依据时返回 insufficient。",
      parameters: {
        type: "object",
        properties: {
          question: {
            type: "string",
            description: "用自然语言描述要核查的具体问题",
          },
        },
        required: ["question"],
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => renderAskResult(value),
      },
      async execute(args) {
        const raw = (await client.ask(String(args?.question || "").trim())) as AskResponse & Record<string, any>;
        return compactAskResult(raw);
      },
    });

    ctx.tools.register({
      name: "suixinji_tasks",
      description:
        "按艾森豪威尔四象限（Q1/Q2/Q3/Q4）和状态（todo/done/cancelled/closed/all）查询用户个人待办任务清单。",
      parameters: {
        type: "object",
        properties: {
          status: {
            type: "string",
            enum: ["todo", "done", "cancelled", "closed", "all"],
            description: "任务状态筛选，默认 todo",
          },
          quadrant: {
            type: "string",
            description: "可选象限过滤，支持逗号分隔如 Q1,Q2",
          },
        },
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => renderTasksResult(value),
      },
      async execute(args) {
        const raw = await client.tasks({
          status: args?.status ? String(args.status) : "todo",
          quadrant: args?.quadrant ? String(args.quadrant) : "",
        });
        return compactTasksResult(raw);
      },
    });

    ctx.tools.register({
      name: "suixinji_profile",
      description:
        "查询用户（或指定人物）的结构化长期画像与按主题整理好的全部偏好集合。用户问“我有什么偏好/我喜欢什么/我讨厌什么”时优先调用此工具。",
      parameters: {
        type: "object",
        properties: {
          subject: {
            type: "string",
            description: "默认 user（本人），查他人填具体称呼",
          },
        },
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => renderProfileResult(value),
      },
      async execute(args) {
        const raw = await client.profile(args?.subject ? String(args.subject) : "user");
        return compactProfileResult(raw);
      },
    });
  }

  // 2. Register static tool guidance in system prompt + dynamic cached context snapshot.
  if (typeof ctx.systemPrompt?.section === "function") {
    ctx.systemPrompt.section({
      name: "plugin:suixinji-memory",
      order: 900,
      text: [
        "你已接入「随心记（Suixinji）」个人长期记忆工具：",
        "- 询问“我有什么偏好 / 我喜欢或讨厌什么 / 我的画像”时，优先调用 `suixinji_profile`（需要按原文核查具体问题时调用 `suixinji_recall`）。",
        "- 询问个人待办、日程、四象限任务时，调用 `suixinji_tasks`。",
        "- 询问过往事实、具体时间地点、项目细节或历史变更时，调用 `suixinji_recall`。",
        "- 当用户明确陈述新的个人偏好、偏好反转、重要个人事实或待办事项时，调用 `suixinji_remember` 记录。",
        "- 请直接调用以上原生工具，不要通过 bash 去翻读插件配置文件或手工发 HTTP 请求。",
      ].join("\n"),
    });
  }

  if (config.injectPrompt !== false && typeof ctx.systemPrompt?.context === "function") {
    ctx.systemPrompt.context({
      name: "plugin:suixinji-memory-context",
      order: 900,
      interpolate: false,
      text: () => {
        const snippet = client.getCachedPromptContext();
        if (!snippet) return "";
        return `### 用户长期记忆摘要（随心记）\n${snippet}\n（需要更完整或精确细节时，请调用 suixinji_profile / suixinji_recall / suixinji_tasks 核查）`;
      },
    });
  }

  // 3. Optional non-blocking passive turn capture.
  if (config.autoCapture && typeof ctx.on === "function") {
    const captureUserText = async (event: any) => {
      const userText = String(
        event?.payload?.userMessage ?? event?.turn?.userMessage ?? event?.userMessage ?? ""
      ).trim();
      // Skip trivial greetings/commands and overly long code dumps.
      if (userText.length < 8 || userText.length > 800 || userText.startsWith("/")) return;
      const turnId = String(event?.payload?.turnId ?? event?.turn?.id ?? "");
      try {
        await client.remember(userText, { idempotencyKey: turnId ? `dsh-turn-${turnId}` : "" });
      } catch (err) {
        ctx.logger?.warn?.("[suixinji-memory] passive capture failed:", err);
      }
    };
    ctx.on("session/event", (ev) => {
      if (ev?.type === "turn_completed") void captureUserText(ev);
    });
    ctx.on("session/turn:end", (ev) => {
      void captureUserText(ev);
    });
  }
}

export default { name, inject, apply };
