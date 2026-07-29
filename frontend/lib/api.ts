export interface ChatResponse {
  reply: string;
  stop_reason: string; // "end_turn" | "pending_approval" | "rejected" | "blocked_by_classifier" | "expired"
  iterations: number;
  approval_id?: string | null;
  tool_name?: string | null;   // Day 42: populated when stop_reason="pending_approval"
  tool_input?: Record<string, unknown> | null;
}

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

// 唯一職責：把一則訊息送到後端 /chat，回傳解析後的 ChatResponse。
// 錯誤往上拋，由呼叫方決定怎麼在 UI 呈現。
export async function sendChat(message: string): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });

  if (!res.ok) {
    // 後端的 4xx/5xx：嘗試讀錯誤訊息，讀不到就給通用訊息
    let detail = `request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      /* 非 JSON 錯誤，沿用通用訊息 */
    }
    throw new Error(detail);
  }

  return (await res.json()) as ChatResponse;
}

// ─── HITL Approval Actions ────────────────────────────────────────────────────

type StatusError = Error & { status?: number };

function parseErrorDetail(body: unknown, status: number): StatusError {
  let detail = `request failed (${status})`;
  if (body && typeof body === "object" && "detail" in body) {
    detail = String((body as { detail: unknown }).detail);
  }
  const err = new Error(detail) as StatusError;
  err.status = status;
  return err;
}

export async function approveAction(approvalId: string): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/approvals/${approvalId}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    let body: unknown;
    try { body = await res.json(); } catch { /* non-JSON */ }
    throw parseErrorDetail(body, res.status);
  }
  return (await res.json()) as ChatResponse;
}

export async function rejectAction(approvalId: string): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/approvals/${approvalId}/reject`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  if (!res.ok) {
    let body: unknown;
    try { body = await res.json(); } catch { /* non-JSON */ }
    throw parseErrorDetail(body, res.status);
  }
  return (await res.json()) as ChatResponse;
}

// ─── SSE Streaming ────────────────────────────────────────────────────────────
//
// EventSource 只支援 GET；後端 /chat/stream 是 POST（需要 body），
// 所以用 fetch + ReadableStream 自行解析 SSE wire format。
//
// SSE wire format（每則事件）：
//   event: <type>\n
//   data: <json>\n
//   \n

export type SecurityTerminalType =
  | "leak_detected"
  | "late_leak_detected"
  | "late_verifier_error";

/** 對齊後端 stream_events.py 的 StreamEventType */
export type SSEEventType =
  | "thinking"
  | "text_delta"
  | "tool_use"
  | "tool_result"
  | "iteration_complete"
  | "done"
  | "error"
  | SecurityTerminalType
  | "pending_approval";

/**
 * A fail-closed terminal event from the output-security boundary.
 *
 * `leak_detected` is emitted before unsafe text is released. The two late
 * events arrive after streamed text may have been shown, so callers must
 * retract that turn. `late_verifier_error` is deliberately distinct from a
 * confirmed leak: the verifier was unavailable, and the backend contained the
 * response as a precaution.
 */
export type SecurityTerminalEvent =
  | { type: "leak_detected"; auditRef: string }
  | { type: "late_leak_detected"; auditRef: string; verdict: string }
  | { type: "late_verifier_error"; auditRef: string; verdict: string };

/**
 * Callbacks for each SSE event type.
 * All callbacks are optional — only wire up what the caller needs.
 */
export interface StreamCallbacks {
  /** LLM 開始新一輪 iteration（iteration = 1-based 計數） */
  onThinking?: (iteration: number) => void;
  /** LLM 輸出一段文字（後端以 block 為單位，非 character；前端自行做打字機） */
  onTextDelta?: (text: string) => void;
  /** 工具呼叫開始（名稱 + 輸入） */
  onToolUse?: (toolName: string, toolInput: Record<string, unknown>) => void;
  /** 工具呼叫結束（名稱 + 狀態 + latency） */
  onToolResult?: (toolName: string, status: string, latencyMs: number) => void;
  /** 一個 iteration 結束 */
  onIterationComplete?: (iteration: number) => void;
  /** 對話結束，帶 conversation_id */
  onDone?: (conversationId: string) => void;
  /** 後端回報錯誤 */
  onError?: (message: string) => void;
  /**
   * Output security ended the stream. Invoked at most once; the reader is
   * cancelled immediately and no `done` event is required.
   */
  onSecurityTerminal?: (event: SecurityTerminalEvent) => void;
  /**
   * Tool requires human approval; no `done` will follow. Caller should surface
   * an approval UI using the existing approve/reject endpoints.
   */
  onPendingApproval?: (
    approvalId: string,
    toolName: string,
    toolInput: Record<string, unknown>,
  ) => void;
}

interface ParsedSSEMessage {
  eventType: string;
  data: Record<string, unknown>;
}

type DispatchResult = "continue" | "security_terminal";

/**
 * POST /chat/stream，透過 fetch + ReadableStream 接收 SSE，
 * 解析每筆事件並呼叫對應的 callback。
 *
 * @param message   使用者訊息
 * @param callbacks 各事件的處理函式（全部選填）
 * @param signal    AbortController.signal，用於取消請求
 */
export async function streamChat(
  message: string,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/chat/stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message }),
      signal,
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error("Unable to reach VaultAgent. Check your connection and try again.", {
      cause: error,
    });
  }

  if (!res.ok) {
    let detail = `request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = String(body.detail);
    } catch {
      /* 非 JSON */
    }
    throw new Error(detail);
  }

  if (!res.body) throw new Error("Response has no body");

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      // 累積 chunk；SSE 事件以空行分隔（支援 LF / CRLF）
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() ?? ""; // 最後一段可能不完整，留待下次

      for (const part of parts) {
        if (!part.trim()) continue;
        if (dispatchSSEMessage(part, callbacks) === "security_terminal") {
          // A security terminal is authoritative even if a broken proxy or
          // server keeps the response open or appends an illegal `done` event.
          try {
            await reader.cancel("security terminal event received");
          } catch {
            // The callback already moved the UI into its fail-closed state. A
            // transport cancellation failure must not downgrade it to error.
          }
          return;
        }
      }
    }

    // Flush decoder（處理最後可能殘留的 bytes）
    const tail = decoder.decode();
    if (tail) buffer += tail;
    if (buffer.trim()) dispatchSSEMessage(buffer, callbacks);
  } finally {
    reader.releaseLock();
  }
}

/**
 * 解析一則 SSE 訊息（event: ... \n data: ... \n）並 dispatch callback。
 * 格式不合 / JSON 解析失敗 → 交給 onError 呈現，避免前端無聲卡住。
 */
function dispatchSSEMessage(msg: string, cb: StreamCallbacks): DispatchResult {
  const parsed = parseSSEMessage(msg);
  if (!parsed) {
    cb.onError?.("Invalid streaming event received.");
    return "continue";
  }

  const { eventType, data } = parsed;

  switch (eventType as SSEEventType) {
    case "thinking":
      cb.onThinking?.(toNumber(data.iteration, 0));
      break;
    case "text_delta":
      cb.onTextDelta?.(toStringValue(data.text));
      break;
    case "tool_use":
      cb.onToolUse?.(
        toStringValue(data.tool_name),
        (data.tool_input ?? {}) as Record<string, unknown>,
      );
      break;
    case "tool_result":
      cb.onToolResult?.(
        toStringValue(data.tool_name),
        toStringValue(data.status),
        toNumber(data.latency_ms, 0),
      );
      break;
    case "iteration_complete":
      cb.onIterationComplete?.(toNumber(data.iteration, 0));
      break;
    case "done":
      cb.onDone?.(toStringValue(data.conversation_id));
      break;
    case "error":
      cb.onError?.(toStringValue(data.message) || "Streaming request failed.");
      break;
    case "leak_detected":
      cb.onSecurityTerminal?.({
        type: "leak_detected",
        auditRef: toStringValue(data.audit_ref),
      });
      return "security_terminal";
    case "late_leak_detected":
      cb.onSecurityTerminal?.({
        type: "late_leak_detected",
        auditRef: toStringValue(data.audit_ref),
        verdict: toStringValue(data.verdict),
      });
      return "security_terminal";
    case "late_verifier_error":
      cb.onSecurityTerminal?.({
        type: "late_verifier_error",
        auditRef: toStringValue(data.audit_ref),
        verdict: toStringValue(data.verdict),
      });
      return "security_terminal";
    case "pending_approval":
      cb.onPendingApproval?.(
        toStringValue(data.approval_id),
        toStringValue(data.tool_name),
        (data.tool_input ?? {}) as Record<string, unknown>,
      );
      break;
    // 未知 event type 靜默略過（保留向後相容）
  }

  return "continue";
}

function parseSSEMessage(msg: string): ParsedSSEMessage | null {
  let eventType = "message";
  const dataLines: string[] = [];

  for (const rawLine of msg.split(/\r?\n/)) {
    if (!rawLine || rawLine.startsWith(":")) continue;

    const colonIndex = rawLine.indexOf(":");
    const field = colonIndex === -1 ? rawLine : rawLine.slice(0, colonIndex);
    const value =
      colonIndex === -1
        ? ""
        : rawLine.slice(colonIndex + 1).replace(/^ /, "");

    if (field === "event") {
      eventType = value.trim();
    } else if (field === "data") {
      dataLines.push(value);
    }
  }

  if (dataLines.length === 0) return null;

  try {
    return {
      eventType,
      data: JSON.parse(dataLines.join("\n")) as Record<string, unknown>,
    };
  } catch {
    return null;
  }
}

function toStringValue(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function toNumber(value: unknown, fallback: number): number {
  return typeof value === "number" ? value : fallback;
}
