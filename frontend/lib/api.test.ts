import { afterEach, describe, expect, it, vi } from "vitest";

import {
  streamChat,
  type SecurityTerminalEvent,
  type StreamCallbacks,
} from "./api";

function sse(eventType: string, data: Record<string, unknown>): string {
  return `event: ${eventType}\ndata: ${JSON.stringify(data)}\n\n`;
}

function mockSSEFetch(...chunks: string[]): void {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });

  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(body, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      }),
    ),
  );
}

function mockOpenSSEFetch(chunk: string) {
  const encoder = new TextEncoder();
  const onCancel = vi.fn();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(encoder.encode(chunk));
    },
    cancel: onCancel,
  });

  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(body, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      }),
    ),
  );
  return onCancel;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("streamChat SSE dispatch", () => {
  it("turns a fetch failure into an actionable network error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    await expect(streamChat("hello", {})).rejects.toThrow(
      "Unable to reach VaultAgent. Check your connection and try again.",
    );
  });

  it.each([
    [
      "leak_detected",
      { audit_ref: "rule-audit-123" },
      { type: "leak_detected", auditRef: "rule-audit-123" },
    ],
    [
      "late_leak_detected",
      { audit_ref: "late-audit-456", verdict: "leak_detected" },
      {
        type: "late_leak_detected",
        auditRef: "late-audit-456",
        verdict: "leak_detected",
      },
    ],
    [
      "late_verifier_error",
      { audit_ref: "verifier-audit-789", verdict: "verifier_error" },
      {
        type: "late_verifier_error",
        auditRef: "verifier-audit-789",
        verdict: "verifier_error",
      },
    ],
  ] as const)("dispatches %s through the unified terminal contract", async (
    eventType,
    data,
    expected,
  ) => {
    mockSSEFetch(sse(eventType, data));
    const onSecurityTerminal = vi.fn<(event: SecurityTerminalEvent) => void>();
    const onDone = vi.fn();

    await streamChat("hello", { onSecurityTerminal, onDone });

    expect(onSecurityTerminal).toHaveBeenCalledOnce();
    expect(onSecurityTerminal).toHaveBeenCalledWith(expected);
    expect(onDone).not.toHaveBeenCalled();
  });

  it("cancels an open response immediately after a security terminal", async () => {
    const onCancel = mockOpenSSEFetch(
      sse("late_verifier_error", {
        audit_ref: "verifier-audit-open",
        verdict: "verifier_error",
      }),
    );
    const onSecurityTerminal = vi.fn();

    await expect(streamChat("hello", { onSecurityTerminal })).resolves.toBeUndefined();

    expect(onSecurityTerminal).toHaveBeenCalledOnce();
    expect(onCancel).toHaveBeenCalledWith("security terminal event received");
  });

  it("ignores trailing and duplicate events after the first security terminal", async () => {
    mockSSEFetch(
      sse("text_delta", { text: "released text" })
        + sse("late_leak_detected", {
          audit_ref: "late-audit-first",
          verdict: "leak_detected",
        })
        + sse("text_delta", { text: "must not be released" })
        + sse("late_verifier_error", {
          audit_ref: "late-audit-second",
          verdict: "verifier_error",
        })
        + sse("done", { conversation_id: "illegal-done" }),
    );
    const onTextDelta = vi.fn();
    const onSecurityTerminal = vi.fn();
    const onDone = vi.fn();

    await streamChat("hello", { onTextDelta, onSecurityTerminal, onDone });

    expect(onTextDelta).toHaveBeenCalledOnce();
    expect(onTextDelta).toHaveBeenCalledWith("released text");
    expect(onSecurityTerminal).toHaveBeenCalledOnce();
    expect(onSecurityTerminal).toHaveBeenCalledWith({
      type: "late_leak_detected",
      auditRef: "late-audit-first",
      verdict: "leak_detected",
    });
    expect(onDone).not.toHaveBeenCalled();
  });

  it("silently ignores unknown event types without invoking callbacks", async () => {
    mockSSEFetch(sse("some_future_event", { value: "future" }));
    const callbacks: StreamCallbacks = {
      onThinking: vi.fn(),
      onTextDelta: vi.fn(),
      onToolUse: vi.fn(),
      onToolResult: vi.fn(),
      onIterationComplete: vi.fn(),
      onDone: vi.fn(),
      onError: vi.fn(),
      onSecurityTerminal: vi.fn(),
      onPendingApproval: vi.fn(),
    };

    await expect(streamChat("hello", callbacks)).resolves.toBeUndefined();

    for (const callback of Object.values(callbacks)) {
      expect(callback).not.toHaveBeenCalled();
    }
  });

  it("still terminates safely when the security callback is omitted", async () => {
    mockSSEFetch(sse("leak_detected", { audit_ref: "rule-audit-123" }));

    await expect(streamChat("hello", {})).resolves.toBeUndefined();
  });

  it("preserves dispatch for existing thinking, text, done, and error events", async () => {
    mockSSEFetch(
      sse("thinking", { iteration: 2 }) +
        sse("text_delta", { text: "partial response" }) +
        sse("done", { conversation_id: "conversation-123" }) +
        sse("error", { message: "backend failure" }),
    );
    const onThinking = vi.fn();
    const onTextDelta = vi.fn();
    const onDone = vi.fn();
    const onError = vi.fn();

    await streamChat("hello", {
      onThinking,
      onTextDelta,
      onDone,
      onError,
    });

    expect(onThinking).toHaveBeenCalledWith(2);
    expect(onTextDelta).toHaveBeenCalledWith("partial response");
    expect(onDone).toHaveBeenCalledWith("conversation-123");
    expect(onError).toHaveBeenCalledWith("backend failure");
  });

  it("routes malformed JSON to onError", async () => {
    mockSSEFetch("event: text_delta\ndata: {not-json}\n\n");
    const onError = vi.fn();

    await streamChat("hello", { onError });

    expect(onError).toHaveBeenCalledOnce();
    expect(onError).toHaveBeenCalledWith("Invalid streaming event received.");
  });

  it("parses an SSE event split across response chunks", async () => {
    const message = sse("late_verifier_error", {
      audit_ref: "split-audit-321",
      verdict: "verifier_error",
    });
    mockSSEFetch(message.slice(0, 17), message.slice(17, 41), message.slice(41));
    const onSecurityTerminal = vi.fn();

    await streamChat("hello", { onSecurityTerminal });

    expect(onSecurityTerminal).toHaveBeenCalledWith({
      type: "late_verifier_error",
      auditRef: "split-audit-321",
      verdict: "verifier_error",
    });
  });

  it("parses a CRLF multi-line security event", async () => {
    mockSSEFetch(
      "event: late_leak_detected\r\n"
        + "data: {\"audit_ref\":\"crlf-audit\",\r\n"
        + "data: \"verdict\":\"leak_detected\"}\r\n\r\n",
    );
    const onSecurityTerminal = vi.fn();

    await streamChat("hello", { onSecurityTerminal });

    expect(onSecurityTerminal).toHaveBeenCalledWith({
      type: "late_leak_detected",
      auditRef: "crlf-audit",
      verdict: "leak_detected",
    });
  });

  it("dispatches pending_approval and does not require a done event", async () => {
    mockSSEFetch(
      sse("pending_approval", {
        approval_id: "approval-123",
        tool_name: "send_email",
        tool_input: { to: "boss@example.com", subject: "Status" },
      }),
    );
    const onPendingApproval = vi.fn();
    const onDone = vi.fn();

    await streamChat("send the update", { onPendingApproval, onDone });

    expect(onPendingApproval).toHaveBeenCalledOnce();
    expect(onPendingApproval).toHaveBeenCalledWith(
      "approval-123",
      "send_email",
      { to: "boss@example.com", subject: "Status" },
    );
    expect(onDone).not.toHaveBeenCalled();
  });
});
