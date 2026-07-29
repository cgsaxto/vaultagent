# Day 112–114 redacted release-audit evidence

Date: 2026-07-29 (Asia/Singapore)

## Scope and safety boundary

This slice audits the current tree, reachable Git history, Python
distributions, frontend standalone output, and both runtime images before any
public release. It does not make the repository public, rewrite history,
rotate credentials, publish a container image, inspect Railway Variables,
submit chat traffic, or call a model.

The project-specific scanner never emits matched values. Its findings contain
only a rule, repository or artifact path, line number when available, and a
short SHA-256 fingerprint. Gitleaks ran with `--redact`, a digest-pinned image,
no network, a read-only input mount, dropped capabilities, and
`no-new-privileges`.

## Day 112: offline current/history scanner

[`scripts/audit_public_release.py`](../../../scripts/audit_public_release.py)
now scans:

- tracked current files without following symlinks;
- every blob reachable from every Git ref;
- author and committer email metadata;
- workstation home paths, Railway public/private hostnames, labeled deployment
  identifiers, private IPv4 literals, risky tracked file types, and PNG
  metadata; and
- unpacked artifact directories without following symlinks.

Tests prove that raw private values never appear in text/JSON output, URL
credentials are not misclassified as personal email, safe example domains
remain usable, current/history scope differs correctly, PNG/risky-file
findings work, and both tracked and artifact symlinks are not followed.

GitHub evidence:

- PR [#12](https://github.com/lduo8438-max/vaultagent/pull/12), squash commit
  `5baa94121484d86d5d3737619ca4c642ad2588e9`;
- [PR CI run 30411945415](https://github.com/lduo8438-max/vaultagent/actions/runs/30411945415),
  successful; and
- [main CI run 30412088120](https://github.com/lduo8438-max/vaultagent/actions/runs/30412088120),
  successful.

Both CI runs passed all six jobs. The staged Gitleaks scan found no leaks.

## Day 113: portable tree and current-tree closure

The hard-coded developer path and fixed local proxy/private-network exports
were removed. `read_file` now receives `READ_FILE_ALLOWED_ROOT` through
Pydantic settings, CLI/API registry construction, `.env.example`, and the
read-only Compose data mount. Deterministic tests cover relative/absolute
in-root reads, traversal, outside paths, symlink escape, missing/directories,
the 1 MB limit, NUL/binary data, invalid UTF-8, and registry wiring.

Current documentation no longer contains the maintainer's Railway origins or
opaque production deployment/conversation identifiers. Exact controlled-probe
IDs remain in a private exclusion manifest so the canonical L1 report can
exclude them without publishing production identifiers. CI now fails closed
on the redacted current-tree audit before the complete-history Gitleaks scan.

Local validation:

- current-tree redacted audit: `CLEAN`, zero findings;
- Python: 251 passed, 12 live integration tests deselected;
- frontend: lint and typecheck passed, 40 tests passed, production build
  passed;
- Python compile/report entry point, Compose parsing, actionlint, and both
  Dockerfile checks passed; and
- staged Gitleaks found no leaks.

GitHub and Railway evidence:

- PR [#13](https://github.com/lduo8438-max/vaultagent/pull/13), squash commit
  `0072873cb66c09db2b6e3edff28ea31a1668c364`;
- [PR CI run 30412775832](https://github.com/lduo8438-max/vaultagent/actions/runs/30412775832),
  successful;
- [main CI run 30412939864](https://github.com/lduo8438-max/vaultagent/actions/runs/30412939864),
  successful;
- Railway backend: the #13 commit was Active and Deployment successful;
- backend `/health`: HTTP 200 with the expected content-free `status=ok`; and
- Railway frontend: the #13 event was `Skipped — No changes to watched files`.

The exact Railway URL and project/service/deployment identifiers are retained
outside the repository. The health request does not create a conversation,
call a model, or enter the L1 cohort.

## Day 114: release artifact audit

Python release artifacts were built offline with `uv build --no-sources`.
Both the unpacked wheel and sdist passed the custom directory audit with zero
findings. Gitleaks scanned the archives and unpacked trees (about 465 KB) with
no leaks.

The actual Docker release path, not a host-generated `.next/standalone`
directory, is authoritative:

- backend image first-party files: custom audit `CLEAN`;
- frontend image first-party server/static files: custom audit `CLEAN`;
- complete backend image `/app`: Gitleaks found no leaks;
- browser static bundle plus frontend app server bundle: Gitleaks found no
  leaks; and
- both images ran as their documented non-root users and contained no
  `.env`, Git metadata, tests, or unreviewed data directory.

The combined frontend image scan produced four `generic-api-key` candidates,
all confined to Next.js server-only `prerender-manifest.json` and
`server-reference-manifest.json`. Key-path-only inspection identified the
standard preview-mode and server-action encryption fields. Their values
changed across independent clean host/container builds, proving they are
framework-generated per-build material rather than repository, `.env`, model,
database, Railway, or Langfuse credentials. They are absent from the browser
static bundle. The source release does not publish a prebuilt container image,
so these server-only generated values are classified as expected image
material, not a source-release credential leak.

A host-generated Next standalone output also embeds its absolute build root.
It is therefore explicitly not a publishable artifact. Release and Railway
builds must continue through the Dockerfile's fixed `/app` build path; the
image first-party audit confirmed no workstation path.

Final local gates passed 253 Python tests with 12 live integrations deselected,
frontend lint/typecheck and all 40 tests, Python compile/report entry point,
both Dockerfile checks with no warnings, Compose parsing, `git diff --check`,
and the current-tree audit.

## Day 114 GitHub and Railway closure

GitHub evidence:

- PR [#14](https://github.com/lduo8438-max/vaultagent/pull/14), squash commit
  `59ec0d16da9899698ef7e66d0baefbccfcce9ec8`;
- [PR CI run 30413856922](https://github.com/lduo8438-max/vaultagent/actions/runs/30413856922),
  successful; and
- [main CI run 30414002851](https://github.com/lduo8438-max/vaultagent/actions/runs/30414002851),
  successful.

Both runs passed Workflow integrity, Backend, Frontend, Python dependency
audit, Secret history scan, and Docker images. GitHub's Railway status contexts
for the #14 main commit reported both backend and frontend successful with
`No deployment needed — watched paths not modified`. The unchanged backend
health endpoint and frontend root both returned HTTP 200. These GETs did not
submit the composer, create a conversation, call a model, or enter the L1
cohort.

No Railway URL, project/service/deployment identifier, private hostname, or
Variable is published in this evidence.

## Complete-history result and public-release blocker

Gitleaks scanned the complete reachable history and found no secrets. The
custom history audit at main commit `59ec0d1` remains `NOT READY`:

- 408 redacted finding locations;
- 9 unique fingerprints;
- 2 unique file-content emails;
- 1 unique Git author email and 2 unique Git committer emails;
- 1 unique workstation home path;
- 1 unique private IPv4 literal; and
- 2 unique Railway domains.

These are PII/infrastructure-linkability findings, not API-key findings. They
remain reachable in historical commits even though the current tree is clean.
Under the user-approved audit-and-block strategy, repository visibility must
remain private. No history rewrite or credential rotation is authorized in
this slice. Day 115–116 must decide and execute an explicitly approved history
remediation before anonymous-clone or public-release rehearsal can pass.

L1 remains shadow-only and continues to accumulate only natural observations.
No audit, health check, or artifact build generated cohort traffic.
