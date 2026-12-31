/**
 * DeepSeek Harness (DSH / Cordis 4) full read/write memory plugin for Suixinji.
 *
 * Exposes 9 clearly separated native tools:
 * - Read (4): `suixinji_profile`, `suixinji_recall`, `suixinji_tasks`, `suixinji_list_notes`
 * - Write/Mutate (5):
 *   - `suixinji_remember`     (append new raw note)
 *   - `suixinji_update_tasks` (batch complete/cancel/reopen/reschedule tasks)
 *   - `suixinji_edit_memory`  (directly edit/archive/restore structured profile/preference/fact cards)
 *   - `suixinji_edit_note`    (edit raw note text and re-extract)
 *   - `suixinji_forget_note`  (forget raw note or redact span with cascading cleanup)
 */

import { SuixinjiMemoryClient, type AskResponse, type SuixinjiPluginConfig } from "./client.js";
import {
  compactAskResult,
  compactProfileResult,
  compactRememberResult,
  compactTasksResult,
  renderAskResult,
  renderBatchTasksResult,
  renderCalendarListResult,
  renderEditMemoryResult,
  renderForgetNoteResult,
  renderNotesListResult,
  renderProfileResult,
  renderRememberResult,
  renderTasksResult,
  type ContentBlock,
} from "./formatters.js";
import { registerSuixinjiWebRoutes, type WebServerLike } from "./web-routes.js";

export type { SuixinjiPluginConfig } from "./client.js";
export { SuixinjiMemoryClient } from "./client.js";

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
  webServer?: WebServerLike;
  on?: (event: string, listener: (payload: any) => void | Promise<void>) => void;
  logger?: { info?: (...args: any[]) => void; warn?: (...args: any[]) => void };
}

export const name = "suixinji-memory";
export const inject = {
  tools: true,
  systemPrompt: false,
  webServer: false,
};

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

  if (typeof ctx.tools?.register === "function") {
    // ==================== READ TOOLS (4) ====================

    ctx.tools.register({
      name: "suixinji_profile",
      description:
        "【查询画像】查询用户（或指定人物）的结构化长期画像、全部偏好主题与稳定事实，并附带每条记录的 memory_id（供 suixinji_edit_memory 直接编辑）。",
      parameters: {
        type: "object",
        properties: {
          subject: { type: "string", description: "默认 user（本人），查他人填具体称呼" },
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

    ctx.tools.register({
      name: "suixinji_recall",
      description:
        "【查询问答】高精度检索用户的个人长期记忆（具体事实、经历、历史演变或带条件偏好），返回带 note_id 的原文引用；无依据时返回 insufficient。",
      parameters: {
        type: "object",
        properties: {
          question: { type: "string", description: "用自然语言描述要核查的具体问题" },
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
        "【查询待办】按四象限（Q1/Q2/Q3/Q4）和状态（todo/done/cancelled/closed/all）查询个人待办清单，返回每条任务的 memory_id（供 suixinji_update_tasks 批量完成/取消/改期）。",
      parameters: {
        type: "object",
        properties: {
          status: {
            type: "string",
            enum: ["todo", "done", "cancelled", "closed", "all"],
            description: "任务状态筛选，默认 todo",
          },
          quadrant: { type: "string", description: "可选象限过滤，支持逗号分隔如 Q1,Q2" },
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
      name: "suixinji_list_notes",
      description:
        "【查询原话】按关键词或时间范围查找用户的原始笔记，返回 note_id、版本号和正文（在修改原话 suixinji_edit_note 或遗忘原话 suixinji_forget_note 之前使用）。",
      parameters: {
        type: "object",
        properties: {
          q: { type: "string", description: "可选关键词过滤（子串匹配原话正文）" },
          start: { type: "string", description: "可选起始时间（ISO-8601，含）" },
          end: { type: "string", description: "可选结束时间（ISO-8601，不含）" },
          limit: { type: "integer", description: "返回条数上限，默认 20，最大 100" },
        },
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => renderNotesListResult(value),
      },
      async execute(args) {
        return client.listNotes({
          q: args?.q ? String(args.q) : "",
          start: args?.start ? String(args.start) : "",
          end: args?.end ? String(args.end) : "",
          limit: args?.limit ? Number(args.limit) : 20,
        });
      },
    });

    // ==================== WRITE / MUTATION TOOLS (5, STRICTLY SEPARATED) ====================

    ctx.tools.register({
      name: "suixinji_remember",
      description:
        "【新增记录】追加写入一条新的用户原话（新偏好、新事实、新约定或新待办），异步抽取入库；若要修改/完成已有任务或纠正已有记忆，请使用对应的专用更新工具。",
      parameters: {
        type: "object",
        properties: {
          content: { type: "string", description: "尽量保留用户原话，包含主体、时间、条件或限制" },
          event_time: { type: "string", description: "可选 ISO-8601 发生时间，缺省按当前时间" },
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
      name: "suixinji_update_tasks",
      description:
        "【修改待办】批量操作已有待办任务（支持一次传多条 memory_id）：标记完成(complete_task)、取消(cancel_task)、重新打开(reopen_task)、改截止时间/调整四象限优先级(update_quadrant)或补充进展/阻塞(update)，同步立即生效。",
      parameters: {
        type: "object",
        properties: {
          updates: {
            type: "array",
            description: "待更新任务列表（每项必须含 memory_id，可先调用 suixinji_tasks 获取）",
            items: {
              type: "object",
              properties: {
                memory_id: { type: "string", description: "任务 memory_id" },
                action: {
                  type: "string",
                  enum: ["complete_task", "cancel_task", "reopen_task", "update_quadrant", "update"],
                  description: "操作类型：complete_task=标记完成，cancel_task=取消，reopen_task=重开，update_quadrant=改象限/截止时间，update=改标题/进展/阻塞",
                },
                title: { type: "string", description: "可选：新标题" },
                summary: { type: "string", description: "可选：新描述摘要" },
                due_at: { type: "string", description: "可选：新截止时间 ISO-8601（如 2026-12-31T18:00:00+08:00）" },
                quadrant: { type: "string", enum: ["Q1", "Q2", "Q3", "Q4"], description: "可选：调整目标象限" },
                importance: { type: "integer", description: "可选：重要度 1-5" },
                urgency: { type: "integer", description: "可选：紧急度 1-5" },
                progress_note: { type: "string", description: "可选：追加一条进展备注" },
                blockers: { type: "array", items: { type: "string" }, description: "可选：阻塞项列表" },
              },
              required: ["memory_id", "action"],
            },
          },
        },
        required: ["updates"],
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => renderBatchTasksResult(value),
      },
      async execute(args) {
        const updates = Array.isArray(args?.updates) ? args.updates : [];
        return client.batchUpdateTasks(updates);
      },
    });

    ctx.tools.register({
      name: "suixinji_edit_memory",
      description:
        "【修改记忆/画像】直接修改、纠错、归档停用或恢复某张结构化记忆卡（个人偏好、用户画像事实、经历卡），默认开启用户锁定防后台覆写；不用于改任务状态（改任务请用 suixinji_update_tasks）。",
      parameters: {
        type: "object",
        properties: {
          memory_id: { type: "string", description: "目标记忆卡 memory_id（可先由 suixinji_profile 获取）" },
          action: {
            type: "string",
            enum: ["update", "archive", "restore"],
            description: "update=直接修改内容，archive=停用/删除该记忆卡，restore=恢复已停用卡片",
          },
          title: { type: "string", description: "可选：修改后的标题" },
          summary: { type: "string", description: "可选：修改后的准确结论/偏好描述" },
          payload_patch: {
            type: "object",
            description: "可选：细粒度字段补丁（如偏好可改 attitude/polarity/details/conditions，事实可改 value）",
          },
          lock_for_user: { type: "boolean", description: "是否锁定防自动覆写，默认 true" },
        },
        required: ["memory_id"],
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => renderEditMemoryResult(value),
      },
      async execute(args) {
        return client.editMemory(String(args?.memory_id || "").trim(), {
          action: (args?.action as "update" | "archive" | "restore") || "update",
          title: args?.title ? String(args.title) : "",
          summary: args?.summary ? String(args.summary) : "",
          payload_patch: args?.payload_patch && typeof args.payload_patch === "object" ? args.payload_patch : undefined,
          lock_for_user: args?.lock_for_user !== false,
        });
      },
    });

    ctx.tools.register({
      name: "suixinji_edit_note",
      description:
        "【修改原话】直接改写一条已记录的原始笔记正文（按 note_id，可先通过 suixinji_list_notes 或 suixinji_recall 引用获取），并自动重新抽取关联记忆卡。",
      parameters: {
        type: "object",
        properties: {
          note_id: { type: "string", description: "目标原始笔记 note_id" },
          new_content: { type: "string", description: "修改后的完整原话正文" },
          re_extract: { type: "boolean", description: "修改后是否重新抽取并同步记忆卡，默认 true" },
        },
        required: ["note_id", "new_content"],
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => renderRememberResult(value),
      },
      async execute(args) {
        const raw = await client.editNote(
          String(args?.note_id || "").trim(),
          String(args?.new_content || "").trim(),
          args?.re_extract !== false
        );
        return compactRememberResult(raw);
      },
    });

    ctx.tools.register({
      name: "suixinji_forget_note",
      description:
        "【遗忘/删除原话】彻底遗忘一条原始笔记（级联清理它支撑的记忆卡和向量），或传入 span_to_forget 仅精准删除该原话中的某一句片段而保留其余内容。",
      parameters: {
        type: "object",
        properties: {
          note_id: { type: "string", description: "目标原始笔记 note_id" },
          span_to_forget: {
            type: "string",
            description: "可选：若只想删除原话中的局部片段（保留同条其余内容），填要删除的精确片段；留空则整条遗忘",
          },
        },
        required: ["note_id"],
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => renderForgetNoteResult(value),
      },
      async execute(args) {
        return client.forgetNote(
          String(args?.note_id || "").trim(),
          args?.span_to_forget ? String(args.span_to_forget) : ""
        );
      },
    });

    // ==================== CALENDAR TOOLS (4, TRACETODO-STYLE) ====================

    ctx.tools.register({
      name: "suixinji_calendar_list",
      description:
        "【查询日历/周历】按起止时间查询用户日程与带截止时间的待办投影，返回每条日程的 id、起止时间、四象限和本周热点小时（供 suixinji_calendar_update/delete 使用）。",
      parameters: {
        type: "object",
        properties: {
          start: { type: "string", description: "起始时间 ISO-8601（含），如 2026-12-28T00:00:00+08:00" },
          end: { type: "string", description: "结束时间 ISO-8601（不含），如 2027-01-04T00:00:00+08:00" },
        },
        required: ["start", "end"],
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => renderCalendarListResult(value),
      },
      async execute(args) {
        return client.listCalendar(String(args?.start || ""), String(args?.end || ""));
      },
    });

    ctx.tools.register({
      name: "suixinji_calendar_create",
      description: "【新增日历日程】在用户的随心记周历/日历上创建一条带明确起止时间的新日程。",
      parameters: {
        type: "object",
        properties: {
          title: { type: "string", description: "日程标题" },
          start_at: { type: "string", description: "开始时间 ISO-8601（建议带 +08:00）" },
          end_at: { type: "string", description: "可选结束时间 ISO-8601，缺省为开始后 1 小时" },
          quadrant: { type: "string", enum: ["Q1", "Q2", "Q3", "Q4"], description: "可选四象限色标，默认 Q2" },
          location: { type: "string", description: "可选地点" },
          notes: { type: "string", description: "可选备注" },
          all_day: { type: "boolean", description: "是否全天日程，默认 false" },
        },
        required: ["title", "start_at"],
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => {
          const it = value?.item || {};
          return [{ type: "text", text: `已创建日程 [id=${it.id || ""}]：${it.title || ""}（${String(it.start_at || "").replace("T", " ").slice(0, 16)}）` }];
        },
      },
      async execute(args) {
        return client.createCalendarEvent({
          title: String(args?.title || ""),
          start_at: String(args?.start_at || ""),
          end_at: args?.end_at ? String(args.end_at) : "",
          quadrant: args?.quadrant ? String(args.quadrant) : "Q2",
          location: args?.location ? String(args.location) : "",
          notes: args?.notes ? String(args.notes) : "",
          all_day: Boolean(args?.all_day),
        });
      },
    });

    ctx.tools.register({
      name: "suixinji_calendar_update",
      description:
        "【修改日历条目】直接修改周历/日历上任意条目（同时支持 cal_* 日程和投影到日历上的任务 memory_id）：改标题、改时间段、调整四象限、标完成或取消。",
      parameters: {
        type: "object",
        properties: {
          id: { type: "string", description: "日程 id（cal_*）或任务 memory_id（可先用 suixinji_calendar_list 获取）" },
          title: { type: "string", description: "可选：新标题" },
          start_at: { type: "string", description: "可选：新开始/截止时间 ISO-8601" },
          end_at: { type: "string", description: "可选：新结束时间 ISO-8601" },
          quadrant: { type: "string", enum: ["Q1", "Q2", "Q3", "Q4"], description: "可选：新象限" },
          status: { type: "string", enum: ["scheduled", "done", "cancelled"], description: "可选：状态" },
          location: { type: "string", description: "可选：地点" },
          notes: { type: "string", description: "可选：备注" },
        },
        required: ["id"],
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => {
          const it = value?.item || {};
          return [{ type: "text", text: `日程已更新 [id=${it.id || it.memory_id || ""}]：${it.title || ""}（status=${it.status || value?.status || "updated"}）` }];
        },
      },
      async execute(args) {
        const id = String(args?.id || "").trim();
        const patch: Record<string, unknown> = {};
        for (const k of ["title", "start_at", "end_at", "quadrant", "status", "location", "notes"]) {
          if (args?.[k] !== undefined && args?.[k] !== "") patch[k] = args[k];
        }
        return client.updateCalendarItem(id, patch);
      },
    });

    ctx.tools.register({
      name: "suixinji_calendar_delete",
      description: "【删除日历条目】删除一条日历日程（cal_*）或取消日历上对应的待办任务。",
      parameters: {
        type: "object",
        properties: {
          id: { type: "string", description: "日程 id（cal_*）或任务 memory_id" },
        },
        required: ["id"],
      },
      output: {
        schema: { type: "object", additionalProperties: true },
        render: (_args, value) => [{ type: "text", text: `已移除日历条目：${value?.deleted || ""}` }],
      },
      async execute(args) {
        return client.deleteCalendarItem(String(args?.id || "").trim());
      },
    });
  }

  // 2. Register static tool routing guide + dynamic cached context snapshot.
  if (typeof ctx.systemPrompt?.section === "function") {
    ctx.systemPrompt.section({
      name: "plugin:suixinji-memory",
      order: 900,
      text: [
        "你已接入「随心记（Suixinji）」个人长期记忆读写工具，请严格按场景选用对应工具：",
        "【只读查询】",
        "- 查个人偏好/全部画像（含 memory_id）：调用 `suixinji_profile`。",
        "- 查具体事实/历史演变/带原文核查（含 note_id）：调用 `suixinji_recall`。",
        "- 查四象限待办任务（含 memory_id）：调用 `suixinji_tasks`。",
        "- 按关键词或日期定位原始笔记（含 note_id）：调用 `suixinji_list_notes`。",
        "【修改与操作】",
        "- 追加记录新偏好/新事实/新待办：调用 `suixinji_remember`。",
        "- 标记任务完成/取消/重开/改截止时间/调四象限：先拿 `memory_id`，再批量调用 `suixinji_update_tasks`。",
        "- 直接修改/纠错/停用用户画像、偏好卡或事实卡：先拿 `memory_id`，再调用 `suixinji_edit_memory`。",
        "- 直接改写某条原始原话正文：先拿 `note_id`，再调用 `suixinji_edit_note`。",
        "- 彻底遗忘某条原话或局部删句：先拿 `note_id`，再调用 `suixinji_forget_note`。",
        "【日历与周历排期】",
        "- 查本周/某天日程与排期：调用 `suixinji_calendar_list`；新增日程调 `suixinji_calendar_create`；改日程时间/标题/状态调 `suixinji_calendar_update`；删除日程调 `suixinji_calendar_delete`。",
        "- 请直接调用以上原生工具，不要通过 bash 读取配置文件或手工发 HTTP 请求。",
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
        return `### 用户长期记忆摘要（随心记）\n${snippet}\n（需要更完整或精确细节时，请调用 suixinji_* 工具核查或操作）`;
      },
    });
  }

  // 3. Register Host HTTP proxy routes for the native DSH visual UI panel.
  registerSuixinjiWebRoutes(ctx.webServer, client, config, ctx.logger);

  // 4. Optional non-blocking passive turn capture.
  if (config.autoCapture && typeof ctx.on === "function") {
    const captureUserText = async (event: any) => {
      const userText = String(
        event?.payload?.userMessage ?? event?.turn?.userMessage ?? event?.userMessage ?? ""
      ).trim();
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
