# Reproducible demo guide

Status: pre-release reference

Last verified: 2026-07-28

## Public default: five-minute offline demo

The public demo is deterministic and does not need API keys, a database,
Railway access, or network access after dependencies are installed. It uses
mocked provider responses to exercise the real L1/L2/L3 gate logic, then runs
the frontend parser, state, and UI tests for all three security-terminal
events.

Use a clean clone and install the locked development dependencies:

```bash
uv lock --check
uv sync --frozen --all-groups

cd frontend
npm ci --ignore-scripts
cd ..
```

Dependency installation contacts package registries and discloses package
names and versions. Review the lockfiles first if that is not acceptable.

Run the demo:

```bash
./scripts/run_offline_demo.sh
```

The runner refuses to start when a root or frontend `.env*` file is present.
It executes the Python portion from an empty temporary directory with inert
environment values and tracing disabled. The demo does not ingest a document,
open a database connection, call a provider, contact Railway, or add an L1
cohort observation.

Expected result:

- Case 1: L1 blocks a direct instruction override before downstream gates.
- Case 2: L2 removes an indirect injection in retrieved content.
- Case 3: L3 blocks a simulated system-prompt disclosure.
- Case 4: a clean control passes all three gates.
- The frontend tests settle `leak_detected`, `late_leak_detected`, and
  `late_verifier_error` without a stuck loading state.

The mocked model verdicts are fixtures. They prove gate placement, short
circuiting, fail-closed state transitions, audit events, and browser-facing
contracts; they do not measure live-model detection quality.

## Security-terminal visual evidence

Day 98 browser evidence shows the three deployed presentation states using
browser-level SSE interception:

- [`leak_detected`: blocked before release](evidence/day98/railway-leak_detected.png)
- [`late_leak_detected`: released output retracted](evidence/day98/railway-late_leak_detected.png)
- [`late_verifier_error`: verification unavailable](evidence/day98/railway-late_verifier_error.png)

The images contain synthetic fixture content. The late-leak presentation is
containment, not cryptographic recall: a modified client or network recorder
may retain bytes received before the terminal event.

## Optional local live path

After reviewing the [threat model](THREAT_MODEL.md), follow the
[deployment guide](DEPLOYMENT.md) to configure your own credentials and start
Docker Compose. Loading the local frontend and calling `/health` or `/ready`
does not invoke a model. Submitting a chat message does.

Use only synthetic, non-sensitive prompts and documents. A live chat can send
content to Anthropic, DeepSeek, Google Gemini, and—when explicitly
enabled—Langfuse. It may incur provider cost and create local conversation,
audit, usage, and L1 shadow-observation records.

The root `demo_day50.py` file is historical Month 2 evidence. It makes real
provider calls, predates the current deployed UI contract, and is not the
public default demo.

## Maintainer Railway release check

The Railway deployment is maintainer-only. Its interactive URL, project IDs,
service IDs, internal hostnames, and Variables must not be placed in public
documentation or screenshots.

The default release check is model-free:

1. confirm both services obey the repository-wide Wait for CI gate;
2. request the backend health endpoint;
3. load the frontend shell without submitting the composer; and
4. check deployment status, browser console, and network failures.

An optional clean-path chat is a release probe, not natural cohort traffic.
Record its server-generated conversation ID and exclude it from the canonical
L1 report. Never generate prompts to increase the cohort count.

## Interpreting the evidence

The small benchmark corpora and deterministic mocks are regression evidence,
not claims of universal prompt-injection or data-loss prevention. L1 remains
shadow-only until the unchanged Day 84 policy-v1 requirements are met and a
human explicitly approves enforcement. See the
[security benchmark](SECURITY_BENCHMARK_M2.md) and
[threat model](THREAT_MODEL.md) for limitations.
