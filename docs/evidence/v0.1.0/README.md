# v0.1.0 public-source release evidence

Date: 2026-08-09 (Asia/Singapore)

This record contains only redacted, reproducible release results. No `.env`
content, provider key, Railway Variable/origin, production prompt/response,
conversation identifier, deployment identifier, or matched scanner value was
read or copied into the evidence.

## Publication preflight

- The canonical and frozen archive repositories were private during preflight;
  the archive push URL was disabled, the canonical remote exposed only `main`,
  and no local or remote version tag existed.
- The prepared `v0.1.0` GitHub Release remained an unpublished draft with no
  assets. No package-registry artifact, image, build output, log, or hosted-demo
  link was attached.
- Current-tree and complete-history redacted audits were `CLEAN`; complete
  history Gitleaks found no leak. Both local environment files were checked by
  path/permission only, remained ignored, and had mode `0600`.
- The production L1 report was not stimulated. L1 remained shadow-only and the
  previously recorded natural cohort remained `NOT READY`.

## Final dependency review

The 2026-08-09 registry audit found newly published advisories after the
private RC freeze. They were treated as release blockers rather than ignored:

- Python `cryptography` moved from 49.0.0 to 50.0.0 for
  `PYSEC-2026-3552`.
- Frontend overrides pin `brace-expansion` 5.0.9 and `nanoid` 3.3.18.
- Direct and Next-overridden PostCSS moved from 8.5.22 to 8.5.26 for
  `GHSA-fxqj-rqcc-2cmp`.

The refreshed frozen graphs report no known vulnerability from pip-audit or
npm audit. No audit exclusion, severity downgrade, lifecycle script, or forced
major upgrade was used.

## Local release gates

- Python: frozen lock, **270 passed / 12 deselected**, compileall, and report
  CLI passed with `cryptography` 50.0.0.
- Frontend: pinned Node 24.18.0/npm 11.16.0 dependency tree, audit, lint,
  typecheck, **40 tests**, and a network-disabled production build passed on
  the same Linux/AMD64 platform used by GitHub CI.
- Backend and frontend Dockerfile checks reported no warning; both runtime
  images built and retained their dedicated non-root users.
- Wheel/sdist, backend first-party files, and frontend browser-static files
  passed the redacted directory audit and network-disabled Gitleaks scan.
- Publication metadata tests enforce the release date, stable public wording,
  source-only boundary, L1 limitation, vulnerability-reporting channel, and
  fixed dependency constraints.

The public transaction remains fail-safe: tag creation, release publication,
visibility change, security settings, anonymous clone reproduction, and final
public evidence are performed only after the publication commit passes private
PR and `main` CI.
