/**
 * Host-side HTTP proxy routes on DSH `ctx.webServer` (Node IncomingMessage / ServerResponse)
 * so the native browser side panel can load live memories, ask grounded questions, and write
 * notes without exposing `apiKey` to browser JS or hitting CORS restrictions.
 */

import type { AskResponse, SuixinjiMemoryClient, SuixinjiPluginConfig } from "./client.js";
import {
  compactAskResult,
  compactProfileResult,
  compactRememberResult,
  compactTasksResult,
} from "./formatters.js";

interface NodeIncomingLike {
  url?: string;
  on: (event: string, listener: (...args: any[]) => void) => void;
  destroy?: () => void;
}

interface NodeResponseLike {
  writeHead: (statusCode: number, headers?: Record<string, string | number>) => void;
  end: (body?: string) => void;
}

export interface WebServerLike {
  register?: (route: {
    method: string;
    path: string;
    handler: (req: NodeIncomingLike, res: NodeResponseLike, peer?: unknown) => Promise<void> | void;
  }) => (() => void) | void;
}

const utf8Encoder = new TextEncoder();
const utf8Decoder = new TextDecoder();

function sendJson(res: NodeResponseLike, payload: unknown, status = 200): void {
  const body = JSON.stringify(payload);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "content-length": utf8Encoder.encode(body).byteLength,
  });
  res.end(body);
}

function readJsonBody(req: NodeIncomingLike, maxBytes = 65536): Promise<Record<string, any>> {
  return new Promise((resolve, reject) => {
    let text = "";
    let total = 0;
    req.on("data", (chunk: Uint8Array | string) => {
      const part = typeof chunk === "string" ? chunk : utf8Decoder.decode(chunk, { stream: true });
      total += typeof chunk === "string" ? utf8Encoder.encode(chunk).byteLength : chunk.byteLength;
      if (total > maxBytes) {
        reject(new Error("Request body too large"));
        req.destroy?.();
        return;
      }
      text += part;
    });
    req.on("end", () => {
      text += utf8Decoder.decode();
      if (!text.trim()) {
        resolve({});
        return;
      }
      try {
        const parsed = JSON.parse(text);
        resolve(parsed && typeof parsed === "object" ? parsed : {});
      } catch {
        reject(new Error("Invalid JSON body"));
      }
    });
    req.on("error", reject);
  });
}

export function registerSuixinjiWebRoutes(
  webServer: WebServerLike | undefined,
  client: SuixinjiMemoryClient,
  config: SuixinjiPluginConfig,
  logger?: { warn?: (...args: any[]) => void }
): void {
  if (typeof webServer?.register !== "function") return;

  // 1. Unified overview endpoint for the visual memory panel.
  webServer.register({
    method: "GET",
    path: "/api/suixinji/overview",
    handler: async (req, res) => {
      try {
        const url = new URL(req.url || "/api/suixinji/overview", "http://127.0.0.1");
        const subject = url.searchParams.get("subject") || "user";
        const taskStatus = url.searchParams.get("task_status") || "todo";

        const [meRes, profileRes, tasksRes] = await Promise.all([
          client.me().catch(() => ({ user_id: "user", space_id: "", rpm_limit: 0, daily_limit: 0 })),
          client.profile(subject),
          client.tasks({ status: taskStatus, limit: 80 }),
        ]);

        const profile = compactProfileResult(profileRes);
        const tasksPack = compactTasksResult(tasksRes);
        const tasks: any[] = tasksPack.tasks || [];
        const themes: any[] = profile.themes || [];
        const prefTotal =
          themes.length > 0
            ? themes.reduce((acc, t) => acc + Number(t.count || t.items?.length || 0), 0)
            : (profile.preferences || []).length;
        const q1Count = tasks.filter((t) => t.quadrant === "Q1" && t.task_status === "todo").length;
        const overdueCount = tasks.filter((t) => t.is_overdue && t.task_status === "todo").length;

        sendJson(res, {
          ok: true,
          user_id: meRes.user_id || "user",
          space_id: meRes.space_id || profile.space_id || tasksPack.space_id || "",
          endpoint: config.endpoint.replace(/\/+$/, ""),
          subject: profile.subject,
          summary: profile.summary,
          themes,
          preferences: profile.preferences,
          fact_cards: profile.fact_cards || [],
          conflicts: profile.conflicts || [],
          tasks,
          counts: {
            preference_themes: themes.length,
            preferences: prefTotal,
            facts: (profile.fact_cards || []).length,
            tasks: tasksPack.total ?? tasks.length,
            q1: q1Count,
            overdue: overdueCount,
          },
          updated_at: new Date().toISOString(),
        });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/overview failed:", err);
        sendJson(
          res,
          { ok: false, error: String(err?.message || err || "Failed to load Suixinji memory overview") },
          502
        );
      }
    },
  });

  // 2. Ask memory endpoint (grounded QA with citations).
  webServer.register({
    method: "POST",
    path: "/api/suixinji/ask",
    handler: async (req, res) => {
      try {
        const body = await readJsonBody(req);
        const question = String(body?.question || "").trim();
        if (!question) {
          sendJson(res, { ok: false, error: "question 不能为空" }, 400);
          return;
        }
        const raw = (await client.ask(question)) as AskResponse & Record<string, any>;
        sendJson(res, { ok: true, ...compactAskResult(raw) });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/ask failed:", err);
        sendJson(res, { ok: false, error: String(err?.message || err) }, 502);
      }
    },
  });

  // 3. Remember endpoint (quick write from sidebar).
  webServer.register({
    method: "POST",
    path: "/api/suixinji/remember",
    handler: async (req, res) => {
      try {
        const body = await readJsonBody(req);
        const content = String(body?.content || "").trim();
        if (!content) {
          sendJson(res, { ok: false, error: "content 不能为空" }, 400);
          return;
        }
        const eventTime = body?.event_time ? String(body.event_time) : "";
        const raw = await client.remember(content, { eventTime });
        sendJson(res, { ok: true, ...compactRememberResult(raw) });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/remember failed:", err);
        sendJson(res, { ok: false, error: String(err?.message || err) }, 502);
      }
    },
  });

  // 4. Knowledge & provenance graph + evolved cards + bi-temporal timeline.
  webServer.register({
    method: "GET",
    path: "/api/suixinji/graph",
    handler: async (req, res) => {
      try {
        const url = new URL(req.url || "/api/suixinji/graph", "http://127.0.0.1");
        const limit = Number(url.searchParams.get("limit") || 55);
        const memoryType = url.searchParams.get("memory_type") || "";
        const data = await client.graph({ limit, memoryType });
        sendJson(res, { ok: true, ...data });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/graph failed:", err);
        sendJson(res, { ok: false, error: String(err?.message || err) }, 502);
      }
    },
  });

  // 5. Memory card version evolution history (`v1 -> v2 -> ...`).
  webServer.register({
    method: "GET",
    path: "/api/suixinji/history",
    handler: async (req, res) => {
      try {
        const url = new URL(req.url || "/api/suixinji/history", "http://127.0.0.1");
        const memoryId = String(url.searchParams.get("id") || "").trim();
        if (!memoryId) {
          sendJson(res, { ok: false, error: "id 不能为空" }, 400);
          return;
        }
        const data = await client.memoryHistory(memoryId);
        sendJson(res, { ok: true, ...data });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/history failed:", err);
        sendJson(res, { ok: false, error: String(err?.message || err) }, 502);
      }
    },
  });

  // 6. Data Flywheel overview (online pool, diagnoses, hard cases bank, iteration curves).
  webServer.register({
    method: "GET",
    path: "/api/suixinji/flywheel",
    handler: async (_req, res) => {
      try {
        const data = await client.flywheel();
        sendJson(res, { ok: true, ...data });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/flywheel failed:", err);
        sendJson(res, { ok: false, error: String(err?.message || err) }, 502);
      }
    },
  });

  // 7. Submit thumbs-up/down feedback into the Data Flywheel pool.
  webServer.register({
    method: "POST",
    path: "/api/suixinji/feedback",
    handler: async (req, res) => {
      try {
        const body = await readJsonBody(req);
        const question = String(body?.question || "").trim();
        const rating = body?.rating === "up" ? "up" : "down";
        if (!question) {
          sendJson(res, { ok: false, error: "question 不能为空" }, 400);
          return;
        }
        const data = await client.submitFeedback({
          question,
          rating,
          failure_type: String(body?.failure_type || ""),
          expected_answer: String(body?.expected_answer || ""),
          notes: String(body?.notes || ""),
          observed_summary: String(body?.observed_summary || ""),
        });
        sendJson(res, { ok: true, ...data });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/feedback failed:", err);
        sendJson(res, { ok: false, error: String(err?.message || err) }, 502);
      }
    },
  });

  // 8. Trigger AI root-cause diagnosis on flywheel pool.
  webServer.register({
    method: "POST",
    path: "/api/suixinji/flywheel/diagnose",
    handler: async (_req, res) => {
      try {
        const data = await client.flywheelDiagnose();
        sendJson(res, { ok: true, ...data });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/flywheel/diagnose failed:", err);
        sendJson(res, { ok: false, error: String(err?.message || err) }, 502);
      }
    },
  });

  // 9. Batch replay open flywheel pool cases.
  webServer.register({
    method: "POST",
    path: "/api/suixinji/flywheel/replay",
    handler: async (req, res) => {
      try {
        const body = await readJsonBody(req);
        const data = await client.flywheelReplay({
          limit: Number(body?.limit || 15),
          autoResolve: Boolean(body?.auto_resolve),
        });
        sendJson(res, { ok: true, ...data });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/flywheel/replay failed:", err);
        sendJson(res, { ok: false, error: String(err?.message || err) }, 502);
      }
    },
  });

  // 10. Batch task completion / cancel / reopen from the visual panel.
  webServer.register({
    method: "POST",
    path: "/api/suixinji/tasks/batch",
    handler: async (req, res) => {
      try {
        const body = await readJsonBody(req);
        const updates = Array.isArray(body?.updates) ? body.updates : [];
        if (updates.length === 0) {
          sendJson(res, { ok: false, error: "updates 不能为空" }, 400);
          return;
        }
        const data = await client.batchUpdateTasks(updates);
        sendJson(res, { ok: true, ...data });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/tasks/batch failed:", err);
        sendJson(res, { ok: false, error: String(err?.message || err) }, 502);
      }
    },
  });

  // 11. Direct memory card edit / archive from the visual panel.
  webServer.register({
    method: "POST",
    path: "/api/suixinji/memory/edit",
    handler: async (req, res) => {
      try {
        const body = await readJsonBody(req);
        const memoryId = String(body?.memory_id || "").trim();
        if (!memoryId) {
          sendJson(res, { ok: false, error: "memory_id 不能为空" }, 400);
          return;
        }
        const data = await client.editMemory(memoryId, {
          action: body?.action || "update",
          title: body?.title,
          summary: body?.summary,
          payload_patch: body?.payload_patch,
          lock_for_user: body?.lock_for_user !== false,
        });
        sendJson(res, { ok: true, ...data });
      } catch (err: any) {
        logger?.warn?.("[suixinji-memory] /api/suixinji/memory/edit failed:", err);
        sendJson(res, { ok: false, error: String(err?.message || err) }, 502);
      }
    },
  });
}
