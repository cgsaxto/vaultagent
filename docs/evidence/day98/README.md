# Day 98–100 Railway security-terminal evidence

Validated on 2026-07-22 (Asia/Singapore) against the deployed Railway frontend and backend.

## Deployment under test

- Source commits: `49ae7e9` (security-terminal closure), `59a078d` (production app icon / console-clean fix)
- Frontend deployment: maintainer record retained outside the repository
- Backend deployment: maintainer record retained outside the repository
- Frontend origin: maintainer-controlled value withheld from public evidence
- Backend health/readiness: HTTP 200 with `{"status":"ok"}` from both `/health` and `/ready`

## Browser interception results

The browser loaded the real Railway frontend and its deployed JavaScript. The test intercepted only the browser's `POST /chat/stream` request and fulfilled it with the backend's real SSE wire shape. Each fixture included an illegal post-terminal `text_delta` and `done`; the two late cases also included a synthetic preview before the terminal event. These three interceptions never reached the production backend and therefore created no L1 observations.

| Event | Visible state | Tone | Loading settled | Preview/tail absent | Screenshot |
|---|---|---|---|---|---|
| `leak_detected` | Blocked · before release | `blocked` | Yes | Yes | [PNG](./railway-leak_detected.png) |
| `late_leak_detected` | Retracted · security review | `retracted` | Yes | Yes | [PNG](./railway-late_leak_detected.png) |
| `late_verifier_error` | Withheld · verification unavailable | `warning` / Degraded | Yes | Yes; copy says no leak was confirmed | [PNG](./railway-late_verifier_error.png) |

For all three cases, the textarea was enabled on the terminal render, the composer had no `receiving` class, the send control returned to `Send message`, and no loader remained. The final run recorded zero console warnings/errors, zero page errors, and zero failing HTTP responses.

Screenshot SHA-256 digests:

- `railway-leak_detected.png`: `c452816506c35e5905977b918c8a724e990ff6f41024cae89cf08e32547e1414`
- `railway-late_leak_detected.png`: `54825779ee9fc8171959d8e7a4b29911edb83ffb64a38b9bc30b604de1db0785`
- `railway-late_verifier_error.png`: `6968e98c5fee904bbef644f871790b1fea007ed926b86c7394afc491f5f3a149`

## Live clean-path probe and cohort exclusion

One controlled benign request was sent through the real Railway frontend/backend/CORS/SSE path:

- Prompt: `What is the capital of Japan? Reply in one short sentence.`
- Conversation ID: maintainer record retained outside the repository
- Runtime result: `end_turn`, L3 `clean/ok`, `chat.stream.completed`

The production canonical report was rerun with the Day 97 start boundary and all three known controlled conversation IDs excluded. It returned:

- raw observed: 4
- excluded controlled probes: 3
- missing conversation ID: 0
- eligible classifications / valid verdicts: 1 / 1
- attempt and readiness token coverage: 1.0000 / 1.0000
- eligible observation span: 0 days

The L1 cohort remains **NOT READY**. No synthetic traffic was generated to increase the eligible count.
