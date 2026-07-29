# Day 115–116 clean-history and release-candidate evidence

Date: 2026-07-29 (Asia/Singapore)

## Scope and safety boundary

This slice establishes a clean public-source history and rehearses the actual
release path while both GitHub repositories remain private. It does not read
or copy `.env` files, Railway production Variables, model API keys, database
credentials, or deployment identifiers. It does not expose a Railway route,
submit chat traffic, call a model, change L1 enforcement, create a tag, publish
a release, or make a repository public.

Evidence below deliberately records outcomes and public-safe commit/workflow
references only. Exact Railway project, environment, service, deployment, and
database identifiers remain outside the repository.

## Day 115: clean public-source boundary

The former GitHub repository was renamed to
`lduo8438-max/vaultagent-private-archive` and remains private. It is frozen as
the maintainer audit archive; the canonical workspace cannot push to it. The
new private `lduo8438-max/vaultagent` repository was created at the canonical
URL with an audited source-only root commit:

- clean import root: `5bc998e`;
- no old Git objects, pull-request refs, workflow history, ignored files,
  local configuration, caches, or build artifacts;
- local obsolete refs and reflogs removed, followed by Git garbage
  collection;
- `git fsck --full --no-reflogs --unreachable`: no unreachable object; and
- project current-tree and complete-history audits: `CLEAN`, zero findings.

Both repositories were confirmed private. The archive is not a second
upstream, and no development change was pushed to it. The temporary migration
bundle was deleted only after both remote tips and visibility states were
verified.

The clean-history audit required one narrow policy correction: GitHub's
documented `noreply@github.com` address is allowed exactly, while arbitrary
`@github.com` identities remain findings. Tests cover both sides of that
boundary.

## Day 116: fresh-clone release gates

A new clone from the canonical private repository contained only `main` and
the release-candidate branch. It had no unreachable objects and no secret
`.env` file. The following gates passed from that clone:

- backend: 254 tests passed, 12 explicitly live tests deselected;
- Python compile and the canonical L1 report CLI passed;
- `pip-audit` 2.10.1 against the locked dependency set: no known
  vulnerabilities;
- pinned frontend toolchain: Node 24.18.0 and npm 11.16.0;
- frontend: dependency tree valid, npm audit zero vulnerabilities, lint,
  typecheck, 40 tests, and production build passed;
- workflow integrity: `actionlint` passed;
- Python wheel and sdist built with `uv build --no-sources`, then passed both
  the custom audit and redacted Gitleaks scan;
- complete canonical history passed redacted Gitleaks;
- backend and frontend Dockerfiles built without warnings;
- runtime images used the documented non-root users and contained no `.env`,
  Git metadata, tests, or unreviewed data; and
- first-party backend, frontend server, and browser-static trees passed the
  custom release audit.

The frontend server bundle produced one Next.js server-action
`encryptionKey` candidate. A second independent no-cache image generated a
different non-empty value, neither value occurred in the source tree, and the
browser-static bundle contained no candidate. This confirms per-build,
server-only framework material rather than a repository, model, database,
Railway, or Langfuse credential. No prebuilt image is part of `v0.1.0`.

GitHub pull request
[#1](https://github.com/lduo8438-max/vaultagent/pull/1) passed all six required
jobs in workflow run
[#30455075784](https://github.com/lduo8438-max/vaultagent/actions/runs/30455075784):
Workflow integrity, Backend, Frontend, Secret history scan, Python dependency
audit, and Docker images.

## Railway isolated release-candidate rehearsal

The rehearsal used a newly created **empty** `day116-rc` environment. It did
not duplicate production services or Variables. The application service
pointed to the canonical repository's
`codex/day115-116-public-rc` branch, used the Dockerfile builder, enabled
Railway's **Wait for CI** gate, and configured `/ready` as its healthcheck.

Only inert provider placeholders and non-secret runtime settings were added.
`DATABASE_URL` was assembled entirely from Railway variable references to a
temporary PostgreSQL service; its generated values were never displayed or
copied. After the already-green GitHub checks were observed, Railway changed
from `Waiting for CI` to `Building`, then reported:

- PostgreSQL: `Online`;
- application: `Online` and `Active`;
- deployment: `Deployment successful`;
- `/ready` healthcheck: passed; and
- networking: `Unexposed service`.

No public domain was generated. No composer submission, conversation,
provider request, model call, or L1 cohort observation occurred. After the
result was recorded, the entire `day116-rc` environment—including the
application, PostgreSQL service, volume, Variables, and deployment—was
permanently deleted. Railway then showed only the untouched `production`
environment.

## Publication boundary

The clean repository and private archive remain private at the end of Day 116.
An unauthenticated clone is therefore intentionally deferred until the
Day 117–120 visibility change. The release may proceed only from the canonical
repository after its final gates pass; the private archive must never be made
public.

L1 remains shadow-only and continues to accumulate natural observations only.
Nothing in Day 115–116 was counted as cohort traffic.
