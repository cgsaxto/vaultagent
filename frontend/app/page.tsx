"use client";

import { useEffect, useRef, useState } from "react";
import HitlApprovalCard from "../components/HitlApprovalCard";
import { useStreamingChat } from "../hooks/useStreamingChat";
import type { SecurityTerminalType } from "../lib/api";

const suggestions = [
  {
    eyebrow: "Knowledge",
    title: "Search the vault",
    prompt: "Summarize the most important ideas in my knowledge vault.",
  },
  {
    eyebrow: "Analysis",
    title: "Inspect a document",
    prompt: "Help me analyze a document for risks and key decisions.",
  },
  {
    eyebrow: "Secure action",
    title: "Plan with approval",
    prompt: "Draft a secure action plan and ask before performing external actions.",
  },
];

type RouteState = "idle" | "active" | "paused" | "complete" | "warning" | "blocked";
type ResponseTone = "normal" | "blocked" | "retracted" | "warning";
type SessionTone = "idle" | "active" | "secure" | "warning" | "danger";

interface SecurityTerminalPresentation {
  badge: string;
  eventCopy: string;
  eventTitle: string;
  lockdown: boolean;
  outputGuardLabel: string;
  responseStateLabel: string;
  responseSubtitle: string;
  responseTone: Exclude<ResponseTone, "normal">;
  routeLabel: string;
  routeNode: "dlp" | "sandbox";
  routeState: Extract<RouteState, "blocked" | "warning">;
  sessionState: string;
  sessionTone: Extract<SessionTone, "warning" | "danger">;
}

const SECURITY_TERMINAL_PRESENTATIONS = {
  leak_detected: {
    badge: "Blocked · before release",
    eventCopy: "Sensitive output was stopped before it could be released or saved.",
    eventTitle: "Sensitive output blocked",
    lockdown: true,
    outputGuardLabel: "Blocked before release",
    responseStateLabel: "Blocked",
    responseSubtitle: "Sensitive output blocked before release",
    responseTone: "blocked",
    routeLabel: "Output blocked before release",
    routeNode: "dlp",
    routeState: "blocked",
    sessionState: "Output blocked",
    sessionTone: "danger",
  },
  late_leak_detected: {
    badge: "Retracted · security review",
    eventCopy: "Previously displayed output was retracted after the independent security review flagged it.",
    eventTitle: "Released output retracted",
    lockdown: true,
    outputGuardLabel: "Output retracted",
    responseStateLabel: "Retracted",
    responseSubtitle: "Released output retracted by security review",
    responseTone: "retracted",
    routeLabel: "Released output retracted",
    routeNode: "dlp",
    routeState: "blocked",
    sessionState: "Output retracted",
    sessionTone: "danger",
  },
  late_verifier_error: {
    badge: "Withheld · verification unavailable",
    eventCopy: "The response was withheld as a precaution because independent verification could not complete; no leak was confirmed.",
    eventTitle: "Verification unavailable",
    lockdown: false,
    outputGuardLabel: "Verification unavailable",
    responseStateLabel: "Degraded",
    responseSubtitle: "Output withheld because verification failed",
    responseTone: "warning",
    routeLabel: "Verification path unavailable",
    routeNode: "sandbox",
    routeState: "warning",
    sessionState: "Verification unavailable",
    sessionTone: "warning",
  },
} satisfies Record<SecurityTerminalType, SecurityTerminalPresentation>;

function securityTerminalPresentation(stopReason?: string) {
  if (!stopReason || !Object.prototype.hasOwnProperty.call(
    SECURITY_TERMINAL_PRESENTATIONS,
    stopReason,
  )) return null;
  return SECURITY_TERMINAL_PRESENTATIONS[stopReason as SecurityTerminalType];
}

function stopReasonLabel(stopReason?: string) {
  if (!stopReason || stopReason === "end_turn") return null;
  const securityPresentation = securityTerminalPresentation(stopReason);
  if (securityPresentation) return securityPresentation.badge;
  const labels: Record<string, string> = {
    pending_approval: "Awaiting approval",
    rejected: "Action rejected",
    blocked_by_classifier: "Blocked by security check",
    expired: "Expired · not performed",
  };
  return labels[stopReason] ?? stopReason;
}

function DataRouteVisualization({
  routeState,
  blockedRouteNode,
  hasLockdown,
  routeLabel,
  compact = false,
}: {
  routeState: RouteState;
  blockedRouteNode: string | null;
  hasLockdown: boolean;
  routeLabel?: string;
  compact?: boolean;
}) {
  return (
    <section className={`route-visual ${routeState}${blockedRouteNode ? ` blocked-${blockedRouteNode}` : ""}${compact ? " compact-route" : ""}`}>
      <div className="route-heading">
        <div>
          <p>Dynamic data route</p>
          <strong>
            {routeLabel ?? (routeState === "active"
              ? "Packet in transit"
              : routeState === "blocked"
                ? "Route severed"
                : routeState === "warning"
                  ? "Verifier unavailable"
                  : routeState === "paused"
                    ? "Awaiting authorization"
                    : routeState === "complete"
                      ? "Route completed"
                      : "Topology ready")}
          </strong>
        </div>
        <span><i /> {routeState === "idle" ? "Standby" : "Live"}</span>
      </div>
      <div
        className="topology-map"
        role="img"
        aria-label="User request routing through firewall, DLP, sandbox, and Vault Core"
      >
        <span className="route-line" aria-hidden="true" />
        <span className="route-packet" aria-hidden="true" />
        <span className="route-break" aria-hidden="true" />

        {[
          ["user", "U", "User"],
          ["firewall", "F", "Firewall"],
          ["dlp", "D", "DLP"],
          ["sandbox", "S", "Sandbox"],
          ["core", "V", "Vault Core"],
        ].map(([id, glyph, label]) => (
          <div
            className={`route-node node-${id}${blockedRouteNode === id ? hasLockdown ? " blocked" : " warning" : ""}`}
            key={id}
          >
            <span aria-hidden="true">{glyph}</span>
            <small>{label}</small>
          </div>
        ))}
      </div>
    </section>
  );
}

export default function ChatPage() {
  const {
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
  } = useStreamingChat();
  const [input, setInput] = useState("");
  const [handshakePhase, setHandshakePhase] = useState<"scanning" | "verified" | null>(null);

  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const handshakeTimers = useRef<Array<ReturnType<typeof setTimeout>>>([]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: loading ? "auto" : "smooth" });
  }, [messages, hitlPending, loading]);

  useEffect(() => () => {
    handshakeTimers.current.forEach((timer) => clearTimeout(timer));
  }, []);

  function submitInput() {
    const text = input.trim();
    if (!text || loading || hitlPending) return;
    setInput("");
    void send(text);
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submitInput();
    }
  }

  function startNewSession() {
    if (loading || handshakePhase) return;
    handshakeTimers.current.forEach((timer) => clearTimeout(timer));
    handshakeTimers.current = [];
    setInput("");
    reset();
    setHandshakePhase("scanning");

    handshakeTimers.current.push(
      setTimeout(() => setHandshakePhase("verified"), 950),
      setTimeout(() => {
        setHandshakePhase(null);
        requestAnimationFrame(() => inputRef.current?.focus());
      }, 1800),
    );
  }

  function chooseSuggestion(prompt: string) {
    setInput(prompt);
    requestAnimationFrame(() => inputRef.current?.focus());
  }

  const latestAssistant = [...messages].reverse().find((message) => message.role === "assistant");
  const latestSecurityPresentation = securityTerminalPresentation(latestAssistant?.stopReason);
  const classifierBlocked = latestAssistant?.stopReason === "blocked_by_classifier";
  const hasLockdown = classifierBlocked || latestSecurityPresentation?.lockdown === true;
  const blockedRouteNode = classifierBlocked
    ? "firewall"
    : latestSecurityPresentation?.routeNode ?? null;
  const routeState: RouteState = latestSecurityPresentation?.routeState
    ?? (classifierBlocked
      ? "blocked"
      : hitlPending
        ? "paused"
        : loading
          ? "active"
          : latestAssistant
            ? "complete"
            : "idle");
  const sessionTone: SessionTone = error
    ? "danger"
    : hitlPending
      ? "warning"
      : loading
        ? "active"
        : latestSecurityPresentation?.sessionTone
          ?? (classifierBlocked
          ? "danger"
          : latestAssistant
            ? "secure"
            : "idle");

  const eventTitle = error
    ? "Request interrupted"
    : hitlPending
      ? "Human approval required"
      : loading
        ? "Secure channel active"
        : latestSecurityPresentation?.eventTitle
          ?? (classifierBlocked
          ? "Safety policy intervened"
          : latestAssistant
            ? "Response delivered"
            : "Ready for a new request");

  const eventCopy = error
    ? "The incomplete response was removed and the composer was released."
    : hitlPending
      ? "An external action is paused until you explicitly decide."
      : loading
        ? "Response blocks are arriving through the guarded stream."
        : latestSecurityPresentation?.eventCopy
          ?? (classifierBlocked
          ? "Unsafe or unverifiable output was replaced with a safe notice."
          : latestAssistant
            ? "The current response reached a terminal state successfully."
            : "No request data has left this workspace in the current session.");

  const sessionState = latestSecurityPresentation?.sessionState
    ?? (sessionTone === "active"
      ? "Monitoring live output"
      : sessionTone === "warning"
        ? "Action safely paused"
        : sessionTone === "danger"
          ? "Attention contained"
          : sessionTone === "secure"
            ? "Response complete"
            : "Defenses ready");

  const outputGuardState = latestSecurityPresentation
    ? latestSecurityPresentation.sessionTone
    : classifierBlocked
      ? "danger"
      : loading
        ? "active"
        : latestAssistant
          ? "complete"
          : "ready";
  const outputGuardLabel = latestSecurityPresentation?.outputGuardLabel
    ?? (classifierBlocked
      ? "Intervention recorded"
      : loading
        ? "Monitoring output"
        : latestAssistant
          ? "Response released"
          : "Policy armed");

  return (
    <main
      className={`vault-shell${hasLockdown ? " lockdown-mode" : ""}`}
      data-security-state={latestSecurityPresentation
        ? latestAssistant?.stopReason
        : classifierBlocked
          ? "blocked_by_classifier"
          : "none"}
    >
      {hasLockdown && (
        <div className="lockdown-effects" aria-hidden="true">
          <span className="lockdown-stripe stripe-top" />
          <span className="lockdown-stripe stripe-right" />
          <span className="lockdown-stripe stripe-bottom" />
          <span className="lockdown-stripe stripe-left" />
          <span className="lockdown-scanlines" />
          <span className="lockdown-glitch glitch-one" />
          <span className="lockdown-glitch glitch-two" />
          <span className="lockdown-label"><i /> Lockdown · route severed</span>
        </div>
      )}
      <aside className="history-panel" aria-label="Conversation navigation">
        <div className="brand-lockup">
          <div className="vault-mark" aria-hidden="true">
            <span />
            <span />
            <span />
          </div>
          <div>
            <p className="brand-name">VaultAgent</p>
            <p className="brand-caption">Secure intelligence</p>
          </div>
        </div>

        <button
          className="new-session-button"
          type="button"
          onClick={startNewSession}
          disabled={loading || handshakePhase !== null}
        >
          <span aria-hidden="true">＋</span>
          New secure session
          <kbd>⌘ N</kbd>
        </button>

        <div className="history-section">
          <div className="section-heading">
            <span>Workspace</span>
            <button type="button" aria-label="Search conversations" disabled title="Conversation archive is not enabled yet">⌕</button>
          </div>
          <div className="history-item active">
            <span className="history-icon" aria-hidden="true">◈</span>
            <span>
              <strong>Current secure session</strong>
              <small>
                {messages.length > 0
                  ? `${messages.length} message ${messages.length === 1 ? "block" : "blocks"}`
                  : "Awaiting first request"}
              </small>
            </span>
            <i aria-hidden="true" />
          </div>
        </div>

        <div className="history-section archive-section">
          <p className="section-label">Encrypted archive</p>
          <div className="archive-empty">
            <span aria-hidden="true">⌁</span>
            <p>Previous sessions will appear here when conversation storage is enabled.</p>
          </div>
        </div>

        <div className="sidebar-status">
          <div className="status-orbit" aria-hidden="true"><span /></div>
          <div>
            <strong>Local vault online</strong>
            <small>Guardrails armed</small>
          </div>
          <span className="status-dot" aria-hidden="true" />
        </div>
      </aside>

      <section className="console-main">
        <header className="workspace-header">
          <div className="mobile-brand">
            <div className="vault-mark compact" aria-hidden="true"><span /><span /><span /></div>
            <strong>VaultAgent</strong>
          </div>
          <div>
            <p className="workspace-kicker">Private workspace</p>
            <h1>Intelligence console</h1>
          </div>
          <div className="header-actions">
            <span className="privacy-pill"><i aria-hidden="true" /> Local context</span>
            <span className="icon-button" aria-hidden="true">•••</span>
            <button
              className="mobile-session-trigger"
              type="button"
              onClick={startNewSession}
              disabled={loading || handshakePhase !== null}
              aria-label="New secure session"
            >
              ＋
            </button>
          </div>
        </header>

        <div className="conversation-viewport">
          {routeState !== "idle" && (
            <div className="mobile-route-slot">
              <DataRouteVisualization
                routeState={routeState}
                blockedRouteNode={blockedRouteNode}
                hasLockdown={hasLockdown}
                routeLabel={latestSecurityPresentation?.routeLabel}
                compact
              />
            </div>
          )}
          {messages.length === 0 && !loading ? (
            <section className="empty-workspace">
              <div className="vault-core" aria-hidden="true">
                <div className="core-halo halo-one" />
                <div className="core-halo halo-two" />
                <div className="core-aperture"><span /></div>
                <i className="orbit-node node-one" />
                <i className="orbit-node node-two" />
                <i className="orbit-node node-three" />
              </div>
              <p className="empty-eyebrow"><span /> Guarded reasoning environment</p>
              <h2>Turn private knowledge<br />into confident action.</h2>
              <p className="empty-copy">
                Ask, analyze, and act through a workspace designed to keep sensitive context controlled.
              </p>

              <div className="suggestion-grid">
                {suggestions.map((suggestion, index) => (
                  <button
                    key={suggestion.title}
                    type="button"
                    onClick={() => chooseSuggestion(suggestion.prompt)}
                  >
                    <span className="suggestion-number">0{index + 1}</span>
                    <span>
                      <small>{suggestion.eyebrow}</small>
                      <strong>{suggestion.title}</strong>
                    </span>
                    <i aria-hidden="true">↗</i>
                  </button>
                ))}
              </div>
            </section>
          ) : (
            <div className="message-thread">
              <div className="thread-intro">
                <span>Current session</span>
                <i />
                <span>Encrypted in transit</span>
              </div>

              {messages.map((message) => {
                if (message.role === "user") {
                  return (
                    <article className="user-turn" key={message.id}>
                      <div className="turn-label">
                        <span>You</span>
                        <small>Just now</small>
                      </div>
                      <div className="user-card">{message.content}</div>
                    </article>
                  );
                }

                const securityPresentation = securityTerminalPresentation(message.stopReason);
                const badge = stopReasonLabel(message.stopReason);
                const responseTone: ResponseTone = securityPresentation?.responseTone
                  ?? (message.stopReason === "blocked_by_classifier" ? "blocked" : "normal");
                const responseSubtitle = message.isStreaming
                  ? "Building a guarded response"
                  : securityPresentation?.responseSubtitle
                    ?? (message.stopReason === "blocked_by_classifier"
                      ? "Request blocked by the input boundary"
                      : "Response complete and delivered");
                const responseStateLabel = message.isStreaming
                  ? "Live"
                  : securityPresentation?.responseStateLabel
                    ?? (message.stopReason === "blocked_by_classifier" ? "Blocked" : "Complete");

                return (
                  <article
                    className={`response-canvas ${responseTone}${message.isStreaming ? " streaming" : ""}`}
                    data-security-state={securityPresentation ? message.stopReason : undefined}
                    key={message.id}
                  >
                    <div className="response-rail" aria-hidden="true">
                      <span /><i /><i /><i />
                    </div>
                    <header className="response-header">
                      <div className="ai-sigil" aria-hidden="true"><span /></div>
                      <div>
                        <strong>VaultAgent</strong>
                        <small>{responseSubtitle}</small>
                      </div>
                      <span className={`response-state ${message.isStreaming ? "live" : responseTone}`}>
                        <i aria-hidden="true" />
                        {responseStateLabel}
                      </span>
                    </header>

                    <div className="response-body">
                      {message.isStreaming && !message.content ? (
                        <div className="secure-thinking">
                          <span className="thinking-core" aria-hidden="true" />
                          <div>
                            <strong>Establishing secure response</strong>
                            <small>Understanding context and opening the guarded stream…</small>
                          </div>
                        </div>
                      ) : (
                        <p>
                          {message.content}
                          {message.isStreaming && <span className="typing-caret" aria-hidden="true" />}
                        </p>
                      )}
                    </div>

                    {(badge || (!message.isStreaming && message.content)) && (
                      <footer className="response-footer">
                        {badge ? <span className={`reason-badge ${responseTone}`}>{badge}</span> : <span />}
                        {!message.isStreaming && message.content && (
                          <div className="response-actions">
                            <button
                              type="button"
                              onClick={() => navigator.clipboard?.writeText(message.content)}
                              aria-label="Copy response"
                            >
                              ⧉ <span>Copy</span>
                            </button>
                          </div>
                        )}
                      </footer>
                    )}
                  </article>
                );
              })}

              <div ref={bottomRef} />
            </div>
          )}
        </div>

        <div className="interaction-dock">
          {hitlPending && (
            <HitlApprovalCard
              approvalId={hitlPending.approvalId}
              toolName={hitlPending.toolName}
              toolInput={hitlPending.toolInput}
              onResolved={resolveHitl}
              onError={hitlError}
            />
          )}

          {error && (
            <div className="error-banner" role="alert">
              <span aria-hidden="true">!</span>
              <div>
                <strong>Secure request interrupted</strong>
                <p>{error}</p>
              </div>
              <div className="error-actions">
                {retryRequest && (
                  <button
                    type="button"
                    className="retry-request"
                    onClick={() => void send(retryRequest)}
                  >
                    ↻ Retry request
                  </button>
                )}
                <button
                  type="button"
                  className="dismiss-error"
                  onClick={dismissError}
                  aria-label="Dismiss error"
                >
                  ×
                </button>
              </div>
            </div>
          )}

          <div className={`composer${loading ? " receiving" : ""}`}>
            <div className="composer-meta">
              <span><i aria-hidden="true" /> Vault context</span>
              <span>External actions require approval</span>
            </div>
            <div className="composer-row">
              <button type="button" className="attach-button" aria-label="Add context" disabled title="Context attachments are not enabled yet">＋</button>
              <textarea
                ref={inputRef}
                value={input}
                onChange={(event) => setInput(event.target.value)}
                onKeyDown={onKeyDown}
                rows={1}
                placeholder={hitlPending ? "Resolve the pending action to continue…" : "Ask VaultAgent anything…"}
                disabled={!!hitlPending}
              />
              <button
                className="send-button"
                type="button"
                onClick={submitInput}
                disabled={loading || !input.trim() || !!hitlPending}
                aria-label={loading ? "Receiving response" : "Send message"}
              >
                {loading ? <span className="send-loader" aria-hidden="true" /> : <span aria-hidden="true">↑</span>}
                <small>{loading ? "Receiving" : "Send"}</small>
              </button>
            </div>
            <div className="composer-footer">
              <span><kbd>Enter</kbd> to send · <kbd>Shift Enter</kbd> for a new line</span>
              <span className="encrypted-label"><i aria-hidden="true" /> Guarded stream</span>
            </div>
          </div>
        </div>
      </section>

      <aside className="security-panel" aria-label="Security status">
        <header className="security-header">
          <div>
            <p>Live assurance</p>
            <h2>Security rail</h2>
          </div>
          <span className={`rail-signal ${sessionTone}`}><i aria-hidden="true" /></span>
        </header>

        <section className={`assurance-card ${sessionTone}`}>
          <div className="assurance-visual" aria-hidden="true">
            <div className="assurance-ring"><span /></div>
            <i /><i /><i />
          </div>
          <p>Session state</p>
          <strong>
            {sessionState}
          </strong>
          <small>Signals reflect the current client-visible request state.</small>
        </section>

        <DataRouteVisualization
          routeState={routeState}
          blockedRouteNode={blockedRouteNode}
          hasLockdown={hasLockdown}
          routeLabel={latestSecurityPresentation?.routeLabel}
        />

        <section className="defense-stack">
          <div className="rail-section-title">
            <span>Request path</span>
            <small>Live</small>
          </div>

          <div className={`defense-step ${loading ? "active" : messages.length ? "complete" : "ready"}`}>
            <span className="step-index">01</span>
            <div><strong>Input boundary</strong><small>{loading ? "Request accepted" : messages.length ? "Request observed" : "Standing by"}</small></div>
            <i aria-hidden="true" />
          </div>
          <div className={`defense-step ${loading ? "active" : latestAssistant ? "complete" : "ready"}`}>
            <span className="step-index">02</span>
            <div><strong>Agent stream</strong><small>{loading ? "Receiving blocks" : latestAssistant ? "Terminal state reached" : "Channel ready"}</small></div>
            <i aria-hidden="true" />
          </div>
          <div className={`defense-step ${outputGuardState}`}>
            <span className="step-index">03</span>
            <div><strong>Output guard</strong><small>{outputGuardLabel}</small></div>
            <i aria-hidden="true" />
          </div>
          <div className={`defense-step ${hitlPending ? "warning" : "ready"}`}>
            <span className="step-index">04</span>
            <div><strong>Human gate</strong><small>{hitlPending ? "Decision required" : "Armed when needed"}</small></div>
            <i aria-hidden="true" />
          </div>
        </section>

        <section className="security-event" role="status" aria-live="polite">
          <div className={`event-icon ${sessionTone}`} aria-hidden="true">{sessionTone === "danger" ? "!" : sessionTone === "warning" ? "Ⅱ" : "✓"}</div>
          <div>
            <p>Latest event</p>
            <strong>{eventTitle}</strong>
            <small>{eventCopy}</small>
          </div>
        </section>

        <footer className="security-footer">
          <span><i aria-hidden="true" /> Audit-safe interface</span>
          <span>Client-visible state only</span>
        </footer>
      </aside>

      {handshakePhase && (
        <section
          className={`session-handshake ${handshakePhase}`}
          role="status"
          aria-live="polite"
          aria-label={handshakePhase === "verified" ? "Key exchange verified and channel encrypted" : "Establishing encrypted session"}
        >
          <div className="handshake-hex" aria-hidden="true">
            <span>7F A2 19 C8 4D 01 E7 6B</span>
            <span>0A FF 31 9E C2 74 88 D0</span>
            <span>D4 63 0B A7 5E 12 F9 20</span>
            <span>91 CE 42 78 0D B3 6A F1</span>
          </div>
          <div className="handshake-card">
            <p className="handshake-eyebrow">
              {handshakePhase === "verified" ? "Identity confirmed" : "Biometric challenge"}
            </p>
            <div className="retina-scanner" aria-hidden="true">
              <span className="retina-ring ring-outer" />
              <span className="retina-ring ring-middle" />
              <span className="retina-ring ring-inner" />
              <span className="retina-pupil" />
              <span className="retina-scanline" />
              <i className="retina-node retina-a" />
              <i className="retina-node retina-b" />
              <i className="retina-node retina-c" />
            </div>
            <h2>{handshakePhase === "verified" ? "Key Exchange Verified" : "Negotiating Ephemeral Key"}</h2>
            <p className="handshake-copy">
              {handshakePhase === "verified"
                ? "Channel Encrypted · secure workspace is ready"
                : "Matching session identity and deriving an isolated channel key…"}
            </p>
            <div className="handshake-progress" aria-hidden="true"><span /></div>
            <div className="handshake-steps">
              <span className="complete"><i /> Biometric match</span>
              <span className={handshakePhase === "verified" ? "complete" : "active"}><i /> Key exchange</span>
              <span className={handshakePhase === "verified" ? "complete" : ""}><i /> Channel encrypted</span>
            </div>
          </div>
        </section>
      )}
    </main>
  );
}
