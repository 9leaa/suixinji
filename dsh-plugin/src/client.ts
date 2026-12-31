/**
 * Lightweight zero-dependency HTTP client for Suixinji Multi-User Memory API (`/api/v1/memory/*`).
 * Space isolation is strictly enforced server-side via the per-user Bearer API key (`sxj_...`).
 */

export interface SuixinjiPluginConfig {
  /** Public HTTPS domain of your Suixinji memory service, e.g. "https://mem.yourdomain.com" */
  endpoint: string;
  /** Per-user Bearer API key issued via POST /api/admin/keys (starts with "sxj_") */
  apiKey: string;
  /** Inject compact Q1 todos + preference summary into every turn's dynamic system prompt (default: true) */
  injectPrompt?: boolean;
  /** Cache TTL in ms for dynamic prompt context injection (default: 60000 = 1 min) */
  contextCacheMs?: number;
  /** Max characters injected into system prompt (default: 1200) */
  maxContextChars?: number;
  /** Passively forward qualifying user turns to POST /api/v1/memory/remember (default: false) */
  autoCapture?: boolean;
  /** HTTP request timeout in ms (default: 22000) */
  timeoutMs?: number;
}

export interface AskResponse {
  status: "complete" | "partial" | "insufficient" | "clarify";
  answer: string;
  claims?: Array<{ text: string; evidence: string[] }>;
  citations?: Array<{ handle: string; note_id: string; quote: string; revision: number }>;
  stop_reason?: string;
}

export interface ContextResponse {
  space_id: string;
  user_id: string;
  q1_count: number;
  preference_theme_count: number;
  prompt_text: string;
}

export class SuixinjiMemoryClient {
  private readonly baseUrl: string;
  private readonly apiKey: string;
  private readonly timeoutMs: number;
  private readonly contextCacheMs: number;
  private readonly maxContextChars: number;
  private cachedPrompt = "";
  private cacheExpiresAt = 0;
  private inflightRefresh: Promise<void> | null = null;

  constructor(config: SuixinjiPluginConfig) {
    this.baseUrl = config.endpoint.replace(/\/+$/, "");
    this.apiKey = config.apiKey.trim();
    this.timeoutMs = config.timeoutMs ?? 22000;
    this.contextCacheMs = config.contextCacheMs ?? 60000;
    this.maxContextChars = config.maxContextChars ?? 1200;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    try {
      const resp = await fetch(`${this.baseUrl}${path}`, {
        ...init,
        signal: controller.signal,
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${this.apiKey}`,
          ...(init.headers || {}),
        },
      });
      if (!resp.ok) {
        const body = await resp.text().catch(() => "");
        throw new Error(`Suixinji HTTP ${resp.status}: ${body.slice(0, 200)}`);
      }
      return (await resp.json()) as T;
    } finally {
      clearTimeout(timer);
    }
  }

  async me(): Promise<{ user_id: string; space_id: string; rpm_limit: number; daily_limit: number }> {
    return this.request("/api/v1/memory/me", { method: "GET" });
  }

  async remember(content: string, opts: { eventTime?: string; idempotencyKey?: string } = {}): Promise<Record<string, unknown>> {
    this.cacheExpiresAt = 0; // Invalidate prompt context cache after a new write.
    return this.request("/api/v1/memory/remember", {
      method: "POST",
      body: JSON.stringify({
        content,
        event_time: opts.eventTime || "",
        idempotency_key: opts.idempotencyKey || "",
      }),
    });
  }

  async ask(question: string): Promise<AskResponse> {
    return this.request<AskResponse>("/api/v1/memory/ask", {
      method: "POST",
      body: JSON.stringify({ question }),
    });
  }

  async tasks(opts: { status?: string; quadrant?: string; limit?: number } = {}): Promise<Record<string, unknown>> {
    const qs = new URLSearchParams();
    if (opts.status) qs.set("status", opts.status);
    if (opts.quadrant) qs.set("quadrant", opts.quadrant);
    if (opts.limit) qs.set("limit", String(opts.limit));
    return this.request(`/api/v1/memory/tasks?${qs.toString()}`, { method: "GET" });
  }

  async profile(subject = "user"): Promise<Record<string, unknown>> {
    const qs = new URLSearchParams({ subject });
    return this.request(`/api/v1/memory/profile?${qs.toString()}`, { method: "GET" });
  }

  async graph(opts: { limit?: number; memoryType?: string } = {}): Promise<Record<string, unknown>> {
    const qs = new URLSearchParams();
    if (opts.limit) qs.set("limit", String(opts.limit));
    if (opts.memoryType) qs.set("memory_type", opts.memoryType);
    return this.request(`/api/v1/memory/graph?${qs.toString()}`, { method: "GET" });
  }

  async memoryHistory(memoryId: string): Promise<Record<string, unknown>> {
    return this.request(`/api/v1/memory/memories/${encodeURIComponent(memoryId)}/history`, { method: "GET" });
  }

  async flywheel(): Promise<Record<string, unknown>> {
    return this.request("/api/v1/memory/flywheel", { method: "GET" });
  }

  async submitFeedback(payload: {
    question: string;
    rating: "up" | "down";
    failure_type?: string;
    expected_answer?: string;
    notes?: string;
    observed_summary?: string;
  }): Promise<Record<string, unknown>> {
    return this.request("/api/v1/memory/feedback", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async flywheelDiagnose(memoryDomain = ""): Promise<Record<string, unknown>> {
    return this.request("/api/v1/memory/flywheel/diagnose", {
      method: "POST",
      body: JSON.stringify(memoryDomain ? { memory_domain: memoryDomain } : {}),
    });
  }

  async flywheelReplay(opts: { limit?: number; autoResolve?: boolean } = {}): Promise<Record<string, unknown>> {
    return this.request("/api/v1/memory/flywheel/replay", {
      method: "POST",
      body: JSON.stringify({ limit: opts.limit ?? 15, auto_resolve: Boolean(opts.autoResolve) }),
    });
  }

  async batchUpdateTasks(updates: Array<Record<string, unknown>>): Promise<Record<string, unknown>> {
    this.cacheExpiresAt = 0;
    return this.request("/api/v1/memory/tasks/batch", {
      method: "POST",
      body: JSON.stringify({ updates }),
    });
  }

  async editMemory(
    memoryId: string,
    payload: {
      action?: "update" | "archive" | "restore";
      title?: string;
      summary?: string;
      payload_patch?: Record<string, unknown>;
      lock_for_user?: boolean;
      expected_version?: number;
    }
  ): Promise<Record<string, unknown>> {
    this.cacheExpiresAt = 0;
    return this.request(`/api/v1/memory/memories/${encodeURIComponent(memoryId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  async listNotes(opts: { q?: string; start?: string; end?: string; limit?: number } = {}): Promise<Record<string, unknown>> {
    const qs = new URLSearchParams();
    if (opts.q) qs.set("q", opts.q);
    if (opts.start) qs.set("start", opts.start);
    if (opts.end) qs.set("end", opts.end);
    if (opts.limit) qs.set("limit", String(opts.limit));
    return this.request(`/api/v1/memory/notes?${qs.toString()}`, { method: "GET" });
  }

  async editNote(noteId: string, newContent: string, reExtract = true): Promise<Record<string, unknown>> {
    this.cacheExpiresAt = 0;
    return this.request(`/api/v1/memory/notes/${encodeURIComponent(noteId)}`, {
      method: "PUT",
      body: JSON.stringify({ new_content: newContent, re_extract: reExtract }),
    });
  }

  async forgetNote(noteId: string, spanToForget = ""): Promise<Record<string, unknown>> {
    this.cacheExpiresAt = 0;
    return this.request(`/api/v1/memory/notes/${encodeURIComponent(noteId)}/forget`, {
      method: "POST",
      body: JSON.stringify({ span_to_forget: spanToForget }),
    });
  }

  async listCalendar(start: string, end: string): Promise<Record<string, unknown>> {
    const qs = new URLSearchParams({ start, end });
    return this.request(`/api/v1/memory/calendar?${qs.toString()}`, { method: "GET" });
  }

  async createCalendarEvent(payload: {
    title: string;
    start_at: string;
    end_at?: string;
    notes?: string;
    location?: string;
    all_day?: boolean;
    quadrant?: string;
  }): Promise<Record<string, unknown>> {
    return this.request("/api/v1/memory/calendar", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async updateCalendarItem(itemId: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    return this.request(`/api/v1/memory/calendar/${encodeURIComponent(itemId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  async deleteCalendarItem(itemId: string): Promise<Record<string, unknown>> {
    return this.request(`/api/v1/memory/calendar/${encodeURIComponent(itemId)}`, {
      method: "DELETE",
    });
  }

  async refreshPortrait(opts: { force?: boolean; resetLocks?: boolean } = {}): Promise<Record<string, unknown>> {
    this.cacheExpiresAt = 0;
    return this.request("/api/v1/memory/portrait/refresh", {
      method: "POST",
      body: JSON.stringify({
        force: opts.force !== false,
        reset_locks: Boolean(opts.resetLocks),
      }),
    });
  }

  async editPortrait(payload: {
    action: "update" | "delete" | "add";
    target: "headline" | "section" | "trait";
    section_id?: string;
    label?: string;
    content?: string;
    trait?: string;
  }): Promise<Record<string, unknown>> {
    this.cacheExpiresAt = 0;
    return this.request("/api/v1/memory/portrait/edit", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async fetchContext(): Promise<ContextResponse> {
    const qs = new URLSearchParams({ max_chars: String(this.maxContextChars) });
    return this.request<ContextResponse>(`/api/v1/memory/context?${qs.toString()}`, { method: "GET" });
  }

  /**
   * Synchronous read for DSH `ctx.systemPrompt.context` with stale-while-revalidate refresh,
   * keeping prompt assembly completely non-blocking and zero-bloat.
   */
  getCachedPromptContext(): string {
    const now = Date.now();
    if (now >= this.cacheExpiresAt && !this.inflightRefresh) {
      this.inflightRefresh = this.fetchContext()
        .then((res) => {
          this.cachedPrompt = res.prompt_text || "";
          this.cacheExpiresAt = Date.now() + this.contextCacheMs;
        })
        .catch(() => {
          // Back off briefly if the remote service is temporarily unreachable.
          this.cacheExpiresAt = Date.now() + 15000;
        })
        .finally(() => {
          this.inflightRefresh = null;
        });
    }
    return this.cachedPrompt;
  }
}
