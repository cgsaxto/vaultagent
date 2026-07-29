"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { streamChat } from "../lib/api";
import type { ChatResponse } from "../lib/api";
import { SECURITY_TERMINAL_MESSAGES } from "../lib/streamMessages";
import { createTextRevealQueue, type TextRevealQueue } from "../lib/textReveal";

export interface StreamingChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  stopReason?: string;
  isStreaming?: boolean;
}

export interface HitlPending {
  approvalId: string;
  toolName: string;
  toolInput: Record<string, unknown>;
}

export interface UseStreamingChatResult {
  messages: StreamingChatMessage[];
  loading: boolean;
  error: string | null;
  retryRequest: string | null;
  hitlPending: HitlPending | null;
  send: (text: string) => Promise<void>;
  dismissError: () => void;
  resolveHitl: (result: ChatResponse) => void;
  hitlError: (message: string) => void;
  reset: () => void;
}

let messageSequence = 0;

function messageId() {
  messageSequence += 1;
  return `message-${Date.now()}-${messageSequence}`;
}

export function useStreamingChat(): UseStreamingChatResult {
  const [messages, setMessages] = useState<StreamingChatMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryRequest, setRetryRequest] = useState<string | null>(null);
  const [hitlPending, setHitlPending] = useState<HitlPending | null>(null);

  const activeReveal = useRef<TextRevealQueue | null>(null);
  const requestGeneration = useRef(0);
  const requestInFlight = useRef(false);
  const hitlPendingRef = useRef<HitlPending | null>(null);

  useEffect(() => () => {
    requestGeneration.current += 1;
    requestInFlight.current = false;
    activeReveal.current?.cancel();
    activeReveal.current = null;
  }, []);

  const send = useCallback(async (requestedText: string) => {
    const text = requestedText.trim();
    if (!text || requestInFlight.current || hitlPendingRef.current) return;

    requestInFlight.current = true;
    const generation = requestGeneration.current + 1;
    requestGeneration.current = generation;

    const userMessage: StreamingChatMessage = {
      id: messageId(),
      role: "user",
      content: text,
    };
    const assistantId = messageId();
    const assistantMessage: StreamingChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      isStreaming: true,
    };

    setError(null);
    setRetryRequest(null);
    setMessages((previous) => [...previous, userMessage, assistantMessage]);
    setLoading(true);

    activeReveal.current?.cancel();

    const isCurrentRequest = () => requestGeneration.current === generation;

    function updateAssistant(patch: Partial<StreamingChatMessage>) {
      setMessages((previous) => previous.map((message) =>
        message.id === assistantId ? { ...message, ...patch } : message,
      ));
    }

    function appendAssistantText(delta: string) {
      setMessages((previous) => previous.map((message) =>
        message.id === assistantId
          ? { ...message, content: message.content + delta }
          : message,
      ));
    }

    function removeAssistant() {
      setMessages((previous) => previous.filter((message) => message.id !== assistantId));
    }

    const prefersReducedMotion = typeof window !== "undefined"
      && typeof window.matchMedia === "function"
      && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const revealQueue = createTextRevealQueue(appendAssistantText, {
      instant: prefersReducedMotion,
    });
    activeReveal.current = revealQueue;

    function cancelReveal() {
      revealQueue.cancel();
      if (activeReveal.current === revealQueue) activeReveal.current = null;
    }

    let settled = false;
    let terminalClaimed = false;

    function claimTerminal() {
      if (settled || terminalClaimed || !isCurrentRequest()) return false;
      terminalClaimed = true;
      return true;
    }

    function settle(action: () => void) {
      if (settled || !isCurrentRequest()) return;
      settled = true;
      action();
      setLoading(false);
      requestInFlight.current = false;
      if (activeReveal.current === revealQueue) activeReveal.current = null;
    }

    try {
      await streamChat(text, {
        onTextDelta: (delta) => {
          if (!terminalClaimed && isCurrentRequest()) revealQueue.enqueue(delta);
        },

        onDone: () => {
          if (!claimTerminal()) return;
          void revealQueue.drain().then(() => {
            settle(() => {
              updateAssistant({ isStreaming: false, stopReason: "end_turn" });
            });
          });
        },

        onPendingApproval: (approvalId, toolName, toolInput) => {
          if (!claimTerminal()) return;
          cancelReveal();
          settle(() => {
            removeAssistant();
            if (!approvalId) {
              setError("Approval is temporarily unavailable.");
              setRetryRequest(text);
              return;
            }
            const pending = { approvalId, toolName, toolInput };
            hitlPendingRef.current = pending;
            setHitlPending(pending);
          });
        },

        onSecurityTerminal: (event) => {
          if (!claimTerminal()) return;
          cancelReveal();
          settle(() => {
            updateAssistant({
              content: SECURITY_TERMINAL_MESSAGES[event.type],
              isStreaming: false,
              stopReason: event.type,
            });
          });
        },

        onError: (message) => {
          if (!claimTerminal()) return;
          cancelReveal();
          settle(() => {
            removeAssistant();
            setError(message);
            setRetryRequest(text);
          });
        },
      });

      if (claimTerminal()) {
        cancelReveal();
        settle(() => {
          removeAssistant();
          setError("Streaming response ended unexpectedly.");
          setRetryRequest(text);
        });
      }
    } catch (caught) {
      if (!claimTerminal()) return;
      cancelReveal();
      settle(() => {
        removeAssistant();
        const message = caught instanceof Error ? caught.message : "Something went wrong.";
        setError(message);
        setRetryRequest(text);
      });
    }
  }, []);

  const dismissError = useCallback(() => {
    setError(null);
    setRetryRequest(null);
  }, []);

  const resolveHitl = useCallback((result: ChatResponse) => {
    hitlPendingRef.current = null;
    setHitlPending(null);
    setMessages((previous) => [
      ...previous,
      {
        id: messageId(),
        role: "assistant",
        content: result.reply || "(no response)",
        stopReason: result.stop_reason,
      },
    ]);
  }, []);

  const hitlError = useCallback((message: string) => {
    hitlPendingRef.current = null;
    setHitlPending(null);
    setError(message);
    setRetryRequest(null);
  }, []);

  const reset = useCallback(() => {
    requestGeneration.current += 1;
    requestInFlight.current = false;
    hitlPendingRef.current = null;
    activeReveal.current?.cancel();
    activeReveal.current = null;
    setMessages([]);
    setLoading(false);
    setError(null);
    setRetryRequest(null);
    setHitlPending(null);
  }, []);

  return {
    messages,
    loading,
    error,
    retryRequest,
    hitlPending,
    send,
    dismissError,
    resolveHitl,
    hitlError,
    reset,
  };
}
