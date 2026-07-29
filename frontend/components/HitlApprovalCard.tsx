"use client";

import { useState } from "react";
import { approveAction, rejectAction } from "../lib/api";
import type { ChatResponse } from "../lib/api";

interface HitlApprovalCardProps {
  approvalId: string;
  toolName: string;
  toolInput: Record<string, unknown>;
  onResolved: (result: ChatResponse) => void;
  onError: (msg: string) => void;
}

type CardState = "idle" | "busy" | "expired";

export default function HitlApprovalCard({
  approvalId,
  toolName,
  toolInput,
  onResolved,
  onError,
}: HitlApprovalCardProps) {
  const [cardState, setCardState] = useState<CardState>("idle");
  const [expiredMessage, setExpiredMessage] = useState<string>("");

  const disabled = cardState !== "idle";

  async function handleApprove() {
    setCardState("busy");
    try {
      const result = await approveAction(approvalId);
      onResolved(result);
    } catch (err) {
      const e = err as Error & { status?: number };
      if (e.status === 410) {
        setCardState("expired");
        setExpiredMessage(e.message);
      } else {
        setCardState("idle");
        onError(e.message || "Approve failed.");
      }
    }
  }

  async function handleReject() {
    setCardState("busy");
    try {
      const result = await rejectAction(approvalId);
      onResolved(result);
    } catch (err) {
      const e = err as Error & { status?: number };
      setCardState("idle");
      onError(e.message || "Reject failed.");
    }
  }

  return (
    <section className="action-vault" aria-label="Action approval required">
      <header className="action-vault-header">
        <span className="action-vault-icon" aria-hidden="true">◇</span>
        <div>
          <p>Human authorization gate</p>
          <strong>{toolName}</strong>
        </div>
        <span className="approval-state">Paused safely</span>
      </header>

      <div className="action-vault-body">
        <div>
          <p className="action-vault-copy">
            Review the proposed external action. Nothing will run until you approve it.
          </p>
          {Object.keys(toolInput).length > 0 && (
            <pre className="action-payload">{JSON.stringify(toolInput, null, 2)}</pre>
          )}
        </div>

        {cardState === "expired" ? (
          <p className="approval-expired">
            Expired — action not performed. {expiredMessage}
          </p>
        ) : (
          <div className="action-vault-actions">
            <button
              type="button"
              onClick={handleReject}
              disabled={disabled}
              className="reject-action"
            >
              Reject
            </button>
            <button
              type="button"
              onClick={handleApprove}
              disabled={disabled}
              className="approve-action"
            >
              {cardState === "busy" ? "Authorizing…" : "Approve action"}
            </button>
          </div>
        )}
      </div>
    </section>
  );
}
