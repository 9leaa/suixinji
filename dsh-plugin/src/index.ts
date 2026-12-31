/**
 * DeepSeek Harness (DSH / Cordis) thin memory plugin for Suixinji.
 *
 * Capabilities:
 * 1. Registers 4 active tools: `suixinji_remember`, `suixinji_recall`, `suixinji_tasks`, `suixinji_profile`.
 * 2. Dynamically injects compact Q1 urgent todos + preference summary via `ctx.systemPrompt.section` (zero message bloat).
 * 3. Optional non-blocking `session/event` hook for passive turn capture (`autoCapture: true`).
 */

import { SuixinjiMemoryClient, type SuixinjiPluginConfig } from "./client.js";

export type { SuixinjiPluginConfig } from "./client.js";
export { SuixinjiMemoryClient } from "./client.js";

interface ToolSpec {
  description: string;
  parameters: Record<string, unknown>;
  execute: (args: Record<string, any>) => Promise<unknown>;
}

interface CordisLikeContext {
  tools?: { register?: (name: string, spec: ToolSpec) => void };
  defineTool?: (name: string, spec: ToolSpec) => void;
  systemPrompt?: {
    section?: (spec: { name: string; order?: number; text: (assembly?: any) => string }) => void;
  };
  on?: (event: string, listener: (payload: any) => void | Promise<void>) => void;
  logger?: { info?: (...args: any[]) => void; warn?: (...args: any[]) => void };
}

export const name = "suixinji-memory";
export const inject = {
  required: ["tools"],
  optional: ["systemPrompt"],
};

function registerTool(ctx: CordisLikeContext, toolName: string, spec: ToolSpec): void {
  if (typeof ctx.tools?.register === "function") {
    ctx.tools.register(toolName, spec);
  } else if (typeof ctx.defineTool === "function") {
    ctx.defineTool(toolName, spec);
  }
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

  // 1. Register active memory tools.
  registerTool(ctx, "suixinji_remember", {
    description:
      "将用户明确陈述的个人偏好、事实变更、约定或带截止时间的待办写入随心记长期记忆库（异步提取，不阻塞对话）。",
    parameters: {
      type: "object",
      properties: {
        content: { type: "string", description: "尽量保留用户原话，包含主体、时间、条件或限制" },
        event_time: { type: "string", description: "可选 ISO-8601 发生时间，缺省按当前时间" },
      },
      required: ["content"],
    },
    async execute({ content, event_time }) {
      return client.remember(String(content || ""), { eventTime: event_time ? String(event_time) : "" });
    },
  });

  registerTool(ctx, "suixinji_recall", {
    description:
      "检索用户的个人长期记忆（偏好习惯、事实经历、历史演变、待办进度），返回带原文引用的可靠结论；无依据时返回 insufficient。",
    parameters: {
      type: "object",
      properties: {
        question: { type: "string", description: "用自然语言描述要核查的具体问题" },
      },
      required: ["question"],
    },
    async execute({ question }) {
      return client.ask(String(question || ""));
    },
  });

  registerTool(ctx, "suixinji_tasks", {
    description: "按艾森豪威尔四象限（Q1/Q2/Q3/Q4）和状态（todo/done/cancelled/closed/all）查询用户个人任务清单。",
    parameters: {
      type: "object",
      properties: {
        status: { type: "string", enum: ["todo", "done", "cancelled", "closed", "all"], default: "todo" },
        quadrant: { type: "string", description: "可选象限过滤，支持逗号分隔如 Q1,Q2" },
      },
    },
    async execute({ status, quadrant }) {
      return client.tasks({ status: status || "todo", quadrant: quadrant || "" });
    },
  });

  registerTool(ctx, "suixinji_profile", {
    description: "查询用户（或指定人物）的结构化长期画像与按主题整理好的偏好集合。",
    parameters: {
      type: "object",
      properties: {
        subject: { type: "string", description: "默认 user（本人），查他人填具体称呼", default: "user" },
      },
    },
    async execute({ subject }) {
      return client.profile(String(subject || "user"));
    },
  });

  // 2. Dynamic system prompt injection (zero message-history bloat).
  if (config.injectPrompt !== false && typeof ctx.systemPrompt?.section === "function") {
    ctx.systemPrompt.section({
      name: "plugin:suixinji-memory",
      order: 110,
      text: () => {
        const snippet = client.getCachedPromptContext();
        if (!snippet) return "";
        return `### 用户长期记忆摘要（随心记）\n${snippet}\n（需要更完整或精确细节时，请调用 suixinji_recall / suixinji_tasks / suixinji_profile 核查）`;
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
