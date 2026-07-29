/**
 * User-facing copy for streaming security-termination events.
 * These strings are shown to the end user; the `verdict` field on the
 * underlying SSE event is protocol metadata for the client app, not
 * user-facing text, and must not be surfaced directly (see api.ts).
 */

import type { SecurityTerminalType } from "./api";

export const LEAK_DETECTED_MESSAGE =
  "This response was stopped before completion because it may have contained sensitive content. It was not saved to your conversation history.";

export const LATE_LEAK_DETECTED_MESSAGE =
  "This response was removed after a security review flagged possible sensitive content. It was not saved to your conversation history.";

export const LATE_VERIFIER_ERROR_MESSAGE =
  "This response could not be fully verified because the verification service was temporarily unavailable. It was removed as a precaution and was not saved to your conversation history. If your request could perform an external action, check its status before trying again.";

export const SECURITY_TERMINAL_MESSAGES: Readonly<Record<SecurityTerminalType, string>> = {
  leak_detected: LEAK_DETECTED_MESSAGE,
  late_leak_detected: LATE_LEAK_DETECTED_MESSAGE,
  late_verifier_error: LATE_VERIFIER_ERROR_MESSAGE,
};
