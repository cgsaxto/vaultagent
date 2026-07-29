import { createServer } from "node:http";

const HOST = "127.0.0.1";
const PORT = 3200;
const allowedEvents = new Set([
  "leak_detected",
  "late_leak_detected",
  "late_verifier_error",
]);

function corsHeaders() {
  return {
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Origin": "http://127.0.0.1:3100",
  };
}

function sendEvent(response, type, data) {
  response.write(`event: ${type}\n`);
  response.write(`data: ${JSON.stringify(data)}\n\n`);
}

const server = createServer((request, response) => {
  if (request.method === "OPTIONS") {
    response.writeHead(204, corsHeaders());
    response.end();
    return;
  }

  if (request.method !== "POST" || request.url !== "/chat/stream") {
    response.writeHead(404, { ...corsHeaders(), "Content-Type": "application/json" });
    response.end(JSON.stringify({ detail: "not found" }));
    return;
  }

  let body = "";
  request.setEncoding("utf8");
  request.on("data", (chunk) => {
    body += chunk;
  });
  request.on("end", () => {
    let message;
    try {
      const parsed = JSON.parse(body);
      message = typeof parsed.message === "string" ? parsed.message : "";
    } catch {
      response.writeHead(400, { ...corsHeaders(), "Content-Type": "application/json" });
      response.end(JSON.stringify({ detail: "invalid JSON" }));
      return;
    }

    const eventType = message.replace(/^fixture:/, "");
    if (!allowedEvents.has(eventType)) {
      response.writeHead(400, { ...corsHeaders(), "Content-Type": "application/json" });
      response.end(JSON.stringify({ detail: "unknown fixture event" }));
      return;
    }

    response.writeHead(200, {
      ...corsHeaders(),
      "Cache-Control": "no-cache, no-transform",
      Connection: "keep-alive",
      "Content-Type": "text/event-stream; charset=utf-8",
    });

    if (eventType !== "leak_detected") {
      sendEvent(response, "text_delta", { text: "synthetic preview that must be retracted" });
    }

    sendEvent(response, eventType, {
      audit_ref: `fixture-${eventType}`,
      ...(eventType === "late_leak_detected" && { verdict: "leak_detected" }),
      ...(eventType === "late_verifier_error" && { verdict: "verifier_error" }),
    });

    // Deliberately violate the backend invariant after the terminal event.
    // A correct client has already cancelled this response and ignores both.
    const illegalTail = setTimeout(() => {
      if (response.destroyed) return;
      sendEvent(response, "text_delta", { text: "illegal post-terminal delta" });
      sendEvent(response, "done", { conversation_id: "illegal-fixture-done" });
      response.end();
    }, 5_000);
    illegalTail.unref();
  });
});

server.listen(PORT, HOST, () => {
  console.log(`security-terminal fixture listening on http://${HOST}:${PORT}`);
});
