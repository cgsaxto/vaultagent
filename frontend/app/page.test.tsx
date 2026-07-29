/**
 * @vitest-environment jsdom
 */

import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { UseStreamingChatResult } from "../hooks/useStreamingChat";
import type { SecurityTerminalType } from "../lib/api";
import {
  LATE_LEAK_DETECTED_MESSAGE,
  LATE_VERIFIER_ERROR_MESSAGE,
  LEAK_DETECTED_MESSAGE,
} from "../lib/streamMessages";
import ChatPage from "./page";

const mocks = vi.hoisted(() => ({
  useStreamingChat: vi.fn(),
}));

vi.mock("../hooks/useStreamingChat", () => ({
  useStreamingChat: mocks.useStreamingChat,
}));

vi.mock("../components/HitlApprovalCard", () => ({
  default: ({
    approvalId,
    toolName,
    toolInput,
  }: {
    approvalId: string;
    toolName: string;
    toolInput: Record<string, unknown>;
  }) => (
    <div
      data-testid="hitl-card"
      data-approval-id={approvalId}
      data-tool-input={JSON.stringify(toolInput)}
    >
      {toolName}
    </div>
  ),
}));

function hookState(overrides: Partial<UseStreamingChatResult> = {}): UseStreamingChatResult {
  return {
    messages: [],
    loading: false,
    error: null,
    retryRequest: null,
    hitlPending: null,
    send: vi.fn().mockResolvedValue(undefined),
    dismissError: vi.fn(),
    resolveHitl: vi.fn(),
    hitlError: vi.fn(),
    reset: vi.fn(),
    ...overrides,
  };
}

beforeEach(() => {
  mocks.useStreamingChat.mockReset();
  mocks.useStreamingChat.mockReturnValue(hookState());
  Element.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  cleanup();
});

describe("ChatPage streaming wiring", () => {
  it("sends trimmed textarea input from the composer", () => {
    const state = hookState();
    mocks.useStreamingChat.mockReturnValue(state);
    render(<ChatPage />);

    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "  inspect this document  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));

    expect(state.send).toHaveBeenCalledWith("inspect this document");
    expect((screen.getByRole("textbox") as HTMLTextAreaElement).value).toBe("");
  });

  it("renders the pending HITL card from hook state", () => {
    mocks.useStreamingChat.mockReturnValue(hookState({
      hitlPending: {
        approvalId: "approval-42",
        toolName: "send_email",
        toolInput: { to: "owner@example.com" },
      },
    }));
    render(<ChatPage />);

    const card = screen.getByTestId("hitl-card");
    expect(card.getAttribute("data-approval-id")).toBe("approval-42");
    expect(card.getAttribute("data-tool-input")).toBe('{"to":"owner@example.com"}');
    expect(card.textContent).toBe("send_email");
  });

  it("wires retry and dismiss actions to the hook", () => {
    const state = hookState({
      error: "network unavailable",
      retryRequest: "original request",
    });
    mocks.useStreamingChat.mockReturnValue(state);
    render(<ChatPage />);

    fireEvent.click(screen.getByRole("button", { name: /Retry request/i }));
    fireEvent.click(screen.getByRole("button", { name: "Dismiss error" }));

    expect(state.send).toHaveBeenCalledWith("original request");
    expect(state.dismissError).toHaveBeenCalledOnce();
  });

  it("disables the send control while the hook is loading", () => {
    mocks.useStreamingChat.mockReturnValue(hookState({ loading: true }));
    render(<ChatPage />);

    const sendButton = screen.getByRole("button", { name: "Receiving response" });
    expect((sendButton as HTMLButtonElement).disabled).toBe(true);
  });

  it.each([
    {
      type: "leak_detected",
      content: LEAK_DETECTED_MESSAGE,
      tone: "blocked",
      responseState: "Blocked",
      badge: "Blocked · before release",
      routeLabel: "Output blocked before release",
      sessionState: "Output blocked",
      eventTitle: "Sensitive output blocked",
      outputGuardLabel: "Blocked before release",
      lockdown: true,
    },
    {
      type: "late_leak_detected",
      content: LATE_LEAK_DETECTED_MESSAGE,
      tone: "retracted",
      responseState: "Retracted",
      badge: "Retracted · security review",
      routeLabel: "Released output retracted",
      sessionState: "Output retracted",
      eventTitle: "Released output retracted",
      outputGuardLabel: "Output retracted",
      lockdown: true,
    },
    {
      type: "late_verifier_error",
      content: LATE_VERIFIER_ERROR_MESSAGE,
      tone: "warning",
      responseState: "Degraded",
      badge: "Withheld · verification unavailable",
      routeLabel: "Verification path unavailable",
      sessionState: "Verification unavailable",
      eventTitle: "Verification unavailable",
      outputGuardLabel: "Verification unavailable",
      lockdown: false,
    },
  ] satisfies Array<{
    type: SecurityTerminalType;
    content: string;
    tone: string;
    responseState: string;
    badge: string;
    routeLabel: string;
    sessionState: string;
    eventTitle: string;
    outputGuardLabel: string;
    lockdown: boolean;
  }>)("renders $type as a distinct settled security state", (expected) => {
    mocks.useStreamingChat.mockReturnValue(hookState({
      messages: [{
        id: `assistant-${expected.type}`,
        role: "assistant",
        content: expected.content,
        stopReason: expected.type,
        isStreaming: false,
      }],
    }));

    const { container } = render(<ChatPage />);

    const shell = container.querySelector("main");
    const response = container.querySelector(".response-canvas");
    expect(shell?.getAttribute("data-security-state")).toBe(expected.type);
    expect(response?.getAttribute("data-security-state")).toBe(expected.type);
    expect(response?.classList.contains(expected.tone)).toBe(true);
    expect(response?.classList.contains("streaming")).toBe(false);
    expect(screen.getByText(expected.content)).toBeTruthy();
    expect(screen.getAllByText(expected.responseState).length).toBeGreaterThan(0);
    expect(screen.getAllByText(expected.badge).length).toBeGreaterThan(0);
    expect(screen.getAllByText(expected.routeLabel).length).toBeGreaterThan(0);
    expect(screen.getAllByText(expected.sessionState).length).toBeGreaterThan(0);
    expect(screen.getAllByText(expected.eventTitle).length).toBeGreaterThan(0);
    expect(screen.getAllByText(expected.outputGuardLabel).length).toBeGreaterThan(0);

    const composer = screen.getByRole("textbox") as HTMLTextAreaElement;
    expect(composer.disabled).toBe(false);
    expect(screen.queryByRole("button", { name: "Receiving response" })).toBeNull();
    expect(container.querySelector(".send-loader")).toBeNull();
    expect(shell?.classList.contains("lockdown-mode")).toBe(expected.lockdown);
  });

  it("does not present verifier unavailability as a confirmed leak", () => {
    mocks.useStreamingChat.mockReturnValue(hookState({
      messages: [{
        id: "assistant-verifier-error",
        role: "assistant",
        content: LATE_VERIFIER_ERROR_MESSAGE,
        stopReason: "late_verifier_error",
        isStreaming: false,
      }],
    }));

    const { container } = render(<ChatPage />);
    const response = container.querySelector(".response-canvas");
    expect(response?.classList.contains("warning")).toBe(true);
    expect(response?.classList.contains("blocked")).toBe(false);
    expect(response?.classList.contains("retracted")).toBe(false);
    expect(screen.getByText(/no leak was confirmed/i)).toBeTruthy();
    expect(container.querySelector(".lockdown-effects")).toBeNull();
  });
});
