# Security policy

VaultAgent is a security-focused research MVP, not a security boundary for
high-risk production data. Please read the known limitations in the
[README](README.md#known-production-gaps) and the
[threat model](docs/THREAT_MODEL.md) before evaluating impact.

## Supported versions

Before the first public release, only the latest commit on `main` is supported.
Once releases exist, only the latest published release is supported. Older
releases, historical commits, forks, and locally modified deployments are not
supported.

| Version | Supported |
|---|---|
| Latest published release | Yes, once available |
| `main` | Yes, only before the first release |
| Older releases or commits | No |

## Reporting a vulnerability

Do not disclose an unpatched vulnerability in a public issue, discussion, pull
request, commit, or social post. At the public launch, this repository will
enable GitHub private vulnerability reporting. Use **Security → Advisories →
Report a vulnerability**, or open:

<https://github.com/lduo8438-max/vaultagent/security/advisories/new>

The private reporting channel is not externally available while the repository
is private. It becomes the sole external security-reporting channel when the
repository is made public. VaultAgent does not publish a personal security
email address.

Include:

- the affected version or commit;
- the component and execution path involved;
- impact and realistic attack prerequisites;
- minimal, redacted reproduction steps;
- whether the issue affects the default configuration; and
- any suggested mitigation.

Never include API keys, `.env` content, access tokens, private prompts or
responses, production logs, database exports, personal information, or live
customer data. Use synthetic placeholders and redact identifiers that are not
needed to reproduce the issue.

The maintainer targets an initial acknowledgement within five business days of
receiving a valid private report. Remediation and disclosure timing depend on
severity and complexity. Please allow a fix and release to be prepared before
public disclosure. There is currently no bug-bounty program or guaranteed
response-time service level.

## Security-relevant scope

Reports are especially useful when they demonstrate:

- unauthorized tool execution or approval-state bypass;
- prompt-injection paths that bypass the documented L1/L2/L3 behavior;
- sensitive-output disclosure beyond the documented streaming boundary;
- cross-conversation data access or authorization failures;
- secret exposure through source, images, logs, CI, or deployment artifacts;
- unsafe dependency, build, or deployment behavior; or
- a denial of service with a practical, bounded reproduction.

The following are documented boundaries, not claims of complete protection:

- L1 is shadow-only until its pre-committed natural-cohort gates are met.
- A modified client or transport recorder may retain bytes observed before a
  late streaming verdict; UI retraction is containment, not cryptographic
  recall.
- L2 and segmented-leak benchmarks use small controlled samples.
- Availability and confidentiality also depend on configured model providers,
  relays, Railway, Postgres, and operator-managed credentials.

A report that demonstrates impact beyond one of these documented boundaries is
still welcome and should be submitted privately.

## Coordinated disclosure

Validated vulnerabilities will be fixed on a private security-advisory branch
where practical, regression-tested, and disclosed with affected versions,
impact, mitigations, and credit if the reporter requests it. Secrets exposed by
an issue are rotated before disclosure. A public advisory is published only
after a fix or explicit mitigation is available.
