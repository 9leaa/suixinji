/**
 * DeepSeek Harness (DSH / Cordis 4) thin memory plugin for Suixinji.
 *
 * Verified against DeepSeek Harness 0.4.x host contracts:
 * - Cordis 4 `inject = { tools: true, systemPrompt: false, webServer: false }`
 * - `ctx.tools.register(tool: ToolDefinition)` with mandatory `output: { schema, render }`
 * - `ctx.systemPrompt.section(...)` for static tool usage guidance
 * - `ctx.systemPrompt.context(...)` (`interpolate: false`) for dynamic cached memory context
 * - `ctx.webServer.register(...)` host HTTP proxy for the native DSH sidebar Memory UI (`dsh.client`)
 */

import { SuixinjiMemoryClient, type AskResponse, type SuixinjiPluginConfig } from "./client.js";
import {
  compactAskResult,
  compactProfileResult,
  compactRememberResult,
  compactTasksResult,
  renderAskResult,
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
// Cordis 4 inject map: true = required service, false = optional service.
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

  // 3. Register Host HTTP proxy routes for the native DSH sidebar Memory UI panel.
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
