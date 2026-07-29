/**
 * @vitest-environment jsdom
 */

import { act, cleanup, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { SecurityTerminalEvent, StreamCallbacks } from "../lib/api";
import {
  LATE_LEAK_DETECTED_MESSAGE,
  LATE_VERIFIER_ERROR_MESSAGE,
  LEAK_DETECTED_MESSAGE,
} from "../lib/streamMessages";
import { useStreamingChat } from "./useStreamingChat";

const mocks = vi.hoisted(() => ({
  streamChat: vi.fn(),
  revealQueues: [] as Array<{
    enqueue: ReturnType<typeof vi.fn>;
    drain: ReturnType<typeof vi.fn>;
    cancel: ReturnType<typeof vi.fn>;
  }>,
}));

vi.mock("../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/api")>();
  return { ...actual, streamChat: mocks.streamChat };
});

vi.mock("../lib/textReveal", () => ({
  createTextRevealQueue: (onReveal: (text: string) => void) => {
    let cancelled = false;
    const queue = {
      enqueue: vi.fn((text: string) => {
        if (!cancelled) onReveal(text);
      }),
      drain: vi.fn(() => Promise.resolve()),
      cancel: vi.fn(() => {
        cancelled = true;
      }),
    };
    mocks.revealQueues.push(queue);
    return queue;
  },
}));

interface Deferred {
  promise: Promise<void>;
  resolve: () => void;
}

function deferred(): Deferred {
  let resolve!: () => void;
  const promise = new Promise<void>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

function holdStream() {
  const pending = deferred();
  let callbacks!: StreamCallbacks;
  mocks.streamChat.mockImplementationOnce(async (_text: string, next: StreamCallbacks) => {
    callbacks = next;
    await pending.promise;
  });
  return {
    pending,
    callbacks: () => callbacks,
  };
}

async function beginSend(text = "hello") {
  const stream = holdStream();
  const hook = renderHook(() => useStreamingChat());
  let sendPromise!: Promise<void>;
  act(() => {
    sendPromise = hook.result.current.send(text);
  });
  await waitFor(() => expect(mocks.streamChat).toHaveBeenCalled());
  return { ...hook, ...stream, sendPromise };
}

async function finishStream(
  stream: { pending: Deferred; sendPromise: Promise<void> },
) {
  await act(async () => {
    stream.pending.resolve();
    await stream.sendPromise;
    await Promise.resolve();
  });
}

function assistantMessage(messages: ReturnType<typeof useStreamingChat>["messages"]) {
  return [...messages].reverse().find((message) => message.role === "assistant");
}

beforeEach(() => {
  mocks.streamChat.mockReset();
  mocks.revealQueues.length = 0;
  window.matchMedia = vi.fn().mockReturnValue({ matches: false });
});

afterEach(() => {
  cleanup();
});

describe("useStreamingChat", () => {
  it("drains revealed deltas in order before completing the assistant message", async () => {
    const stream = await beginSend("explain the vault");

    act(() => {
      stream.callbacks().onTextDelta?.("Guarded ");
      stream.callbacks().onTextDelta?.("response");
      stream.callbacks().onDone?.("conversation-1");
    });
    await finishStream(stream);

    expect(mocks.revealQueues[0].drain).toHaveBeenCalledOnce();
    expect(assistantMessage(stream.result.current.messages)).toMatchObject({
      content: "Guarded response",
      isStreaming: false,
      stopReason: "end_turn",
    });
    expect(stream.result.current.loading).toBe(false);
  });

  it.each([
    [
      { type: "leak_detected", auditRef: "rule-audit" },
      LEAK_DETECTED_MESSAGE,
    ],
    [
      {
        type: "late_leak_detected",
        auditRef: "late-audit",
        verdict: "leak_detected",
      },
      LATE_LEAK_DETECTED_MESSAGE,
    ],
    [
      {
        type: "late_verifier_error",
        auditRef: "verifier-audit",
        verdict: "verifier_error",
      },
      LATE_VERIFIER_ERROR_MESSAGE,
    ],
  ] as const)("settles $0.type immediately as a protected terminal response", async (
    event,
    content,
  ) => {
    const stream = await beginSend();

    act(() => {
      stream.callbacks().onSecurityTerminal?.(event as SecurityTerminalEvent);
    });

    expect(assistantMessage(stream.result.current.messages)).toMatchObject({
      content,
      isStreaming: false,
      stopReason: event.type,
    });
    expect(stream.result.current.loading).toBe(false);
    expect(stream.result.current.retryRequest).toBeNull();
    expect(mocks.revealQueues[0].cancel).toHaveBeenCalledOnce();

    // The mocked transport is deliberately still open. Finishing it must not
    // replace the security state with the unexpected-end fallback.
    await finishStream(stream);
    expect(stream.result.current.error).toBeNull();
  });

  it("retracts already revealed text and ignores callbacks after a late leak", async () => {
    const stream = await beginSend();

    act(() => {
      stream.callbacks().onTextDelta?.("sensitive text already revealed");
    });
    expect(assistantMessage(stream.result.current.messages)?.content).toBe(
      "sensitive text already revealed",
    );

    act(() => {
      stream.callbacks().onSecurityTerminal?.({
        type: "late_leak_detected",
        auditRef: "late-audit",
        verdict: "leak_detected",
      });
      stream.callbacks().onTextDelta?.("must never appear");
      stream.callbacks().onDone?.("illegal-done");
      stream.callbacks().onError?.("illegal-error");
    });

    expect(assistantMessage(stream.result.current.messages)).toMatchObject({
      content: LATE_LEAK_DETECTED_MESSAGE,
      isStreaming: false,
      stopReason: "late_leak_detected",
    });
    expect(stream.result.current.loading).toBe(false);
    expect(stream.result.current.error).toBeNull();
    expect(stream.result.current.retryRequest).toBeNull();

    await finishStream(stream);
  });

  it("pauses for HITL and removes the unfinished assistant message", async () => {
    const stream = await beginSend("perform an action");

    act(() => {
      stream.callbacks().onPendingApproval?.("approval-7", "send_email", { to: "owner@example.com" });
    });
    await finishStream(stream);

    expect(stream.result.current.hitlPending).toEqual({
      approvalId: "approval-7",
      toolName: "send_email",
      toolInput: { to: "owner@example.com" },
    });
    expect(stream.result.current.messages.map((message) => message.role)).toEqual(["user"]);
    expect(stream.result.current.loading).toBe(false);
  });

  it("reports an unavailable HITL approval id as retryable", async () => {
    const stream = await beginSend("perform an action");

    act(() => {
      stream.callbacks().onPendingApproval?.("", "send_email", {});
    });
    await finishStream(stream);

    expect(stream.result.current.hitlPending).toBeNull();
    expect(stream.result.current.error).toBe("Approval is temporarily unavailable.");
    expect(stream.result.current.retryRequest).toBe("perform an action");
    expect(assistantMessage(stream.result.current.messages)).toBeUndefined();
  });

  it("removes an errored assistant and retries as a fresh request", async () => {
    const first = await beginSend("retry me");

    act(() => first.callbacks().onError?.("network unavailable"));
    await finishStream(first);
    expect(first.result.current.error).toBe("network unavailable");
    expect(first.result.current.retryRequest).toBe("retry me");
    expect(first.result.current.messages).toHaveLength(1);

    const second = holdStream();
    let retryPromise!: Promise<void>;
    act(() => {
      retryPromise = first.result.current.send(first.result.current.retryRequest!);
    });
    await waitFor(() => expect(mocks.streamChat).toHaveBeenCalledTimes(2));

    expect(first.result.current.messages.map((message) => message.role)).toEqual([
      "user",
      "user",
      "assistant",
    ]);
    expect(first.result.current.error).toBeNull();
    act(() => second.callbacks().onError?.("still unavailable"));
    await finishStream({ pending: second.pending, sendPromise: retryPromise });
  });

  it("keeps the first terminal event when done is followed by an error", async () => {
    const stream = await beginSend();

    act(() => {
      stream.callbacks().onTextDelta?.("final text");
      stream.callbacks().onDone?.("conversation-1");
      stream.callbacks().onError?.("spurious late error");
    });
    await finishStream(stream);

    expect(stream.result.current.error).toBeNull();
    expect(stream.result.current.retryRequest).toBeNull();
    expect(assistantMessage(stream.result.current.messages)).toMatchObject({
      content: "final text",
      isStreaming: false,
      stopReason: "end_turn",
    });
  });

  it("uses the unexpected-end fallback when no terminal event arrives", async () => {
    mocks.streamChat.mockResolvedValueOnce(undefined);
    const { result } = renderHook(() => useStreamingChat());

    await act(async () => {
      await result.current.send("unfinished request");
    });

    expect(result.current.error).toBe("Streaming response ended unexpectedly.");
    expect(result.current.retryRequest).toBe("unfinished request");
    expect(result.current.loading).toBe(false);
    expect(result.current.messages.map((message) => message.role)).toEqual(["user"]);

    act(() => result.current.reset());
    expect(result.current.messages).toEqual([]);
    expect(result.current.error).toBeNull();
    expect(result.current.retryRequest).toBeNull();
  });

  it("converts a thrown transport exception into a retryable error", async () => {
    mocks.streamChat.mockRejectedValueOnce(new Error("transport failed"));
    const { result } = renderHook(() => useStreamingChat());

    await act(async () => {
      await result.current.send("throwing request");
    });

    expect(result.current.error).toBe("transport failed");
    expect(result.current.retryRequest).toBe("throwing request");
    expect(result.current.loading).toBe(false);
    expect(result.current.messages.map((message) => message.role)).toEqual(["user"]);

    act(() => result.current.dismissError());
    expect(result.current.error).toBeNull();
    expect(result.current.retryRequest).toBeNull();
  });

  it("resolves HITL with a final assistant response", async () => {
    const stream = await beginSend("approved action");
    act(() => stream.callbacks().onPendingApproval?.("approval-1", "write_file", { path: "notes.md" }));
    await finishStream(stream);

    act(() => {
      stream.result.current.resolveHitl({
        reply: "Action completed.",
        stop_reason: "end_turn",
        iterations: 2,
      });
    });

    expect(stream.result.current.hitlPending).toBeNull();
    expect(assistantMessage(stream.result.current.messages)).toMatchObject({
      content: "Action completed.",
      stopReason: "end_turn",
    });
  });

  it("surfaces a HITL resolution error without making the original request retryable", async () => {
    const stream = await beginSend("rejected action");
    act(() => stream.callbacks().onPendingApproval?.("approval-2", "write_file", {}));
    await finishStream(stream);

    act(() => stream.result.current.hitlError("Approval expired."));

    expect(stream.result.current.hitlPending).toBeNull();
    expect(stream.result.current.error).toBe("Approval expired.");
    expect(stream.result.current.retryRequest).toBeNull();
  });

  it("reset clears a pending HITL decision and its conversation", async () => {
    const stream = await beginSend("pending reset");
    act(() => stream.callbacks().onPendingApproval?.("approval-reset", "write_file", {}));
    await finishStream(stream);
    expect(stream.result.current.hitlPending?.approvalId).toBe("approval-reset");

    act(() => stream.result.current.reset());

    expect(stream.result.current.hitlPending).toBeNull();
    expect(stream.result.current.messages).toEqual([]);
  });

  it("resets conversation state and cancels the active reveal queue", async () => {
    const stream = await beginSend("active request");
    act(() => {
      stream.callbacks().onTextDelta?.("partial");
      stream.result.current.reset();
    });

    expect(stream.result.current.messages).toEqual([]);
    expect(stream.result.current.loading).toBe(false);
    expect(stream.result.current.error).toBeNull();
    expect(stream.result.current.retryRequest).toBeNull();
    expect(stream.result.current.hitlPending).toBeNull();
    expect(mocks.revealQueues[0].cancel).toHaveBeenCalledOnce();

    act(() => {
      stream.callbacks().onError?.("stale error");
      stream.callbacks().onSecurityTerminal?.({
        type: "late_verifier_error",
        auditRef: "stale-verifier",
        verdict: "verifier_error",
      });
      stream.pending.resolve();
    });
    await stream.sendPromise;
    expect(stream.result.current.error).toBeNull();
    expect(stream.result.current.messages).toEqual([]);
  });

  it("cancels the reveal queue and ignores a terminal callback after unmount", async () => {
    const stream = await beginSend("unmounted request");

    act(() => stream.unmount());
    expect(mocks.revealQueues[0].cancel).toHaveBeenCalledOnce();

    expect(() => {
      stream.callbacks().onSecurityTerminal?.({
        type: "late_leak_detected",
        auditRef: "stale-after-unmount",
        verdict: "leak_detected",
      });
    }).not.toThrow();

    stream.pending.resolve();
    await stream.sendPromise;
  });
});
