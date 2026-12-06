# Release procedure

Release contract: public, source-only `v0.1.0`; no hosted demo or binary assets

VaultAgent releases source code through GitHub. The initial `v0.1.0` release
does **not** publish to PyPI or npm, does not publish a prebuilt container
image, and does not publish or link the maintainer-funded Railway deployment.
The frontend package remains private because it is an application, not an npm
library.

L1 remains shadow-only until the separately documented natural-cohort gates
pass and a human explicitly approves enforcement. A source release must not
be described as enabling L1 protection for live traffic.

## Roles and repositories

- `cgsaxto/vaultagent` (formerly `lduo8438-max/vaultagent`) is the canonical source repository.
- `cgsaxto/vaultagent-private-archive` (formerly `lduo8438-max/vaultagent-private-archive`) is a private, frozen audit archive.
  It must never be made public and must not be used as a development upstream.
- The canonical workspace must keep the archive remote's push URL disabled.

The release manager performs the transaction. A second maintainer is not
required for this learning project, so automated tests, reproducible evidence,
and GitHub CI are the independent checks.

## Private release-candidate preflight

Complete these checks while the canonical repository is still private:

1. Confirm `main` is clean, synchronized with `origin/main`, and the only
   canonical branch.
2. Confirm the canonical and archive repositories are private, the archive
   push URL is disabled, and no release or version tag exists.
3. Run the current-tree and complete-history redacted audits, Gitleaks, and
   `git fsck`; findings and unreachable objects are release blockers.
4. From a fresh authenticated clone, run locked backend/frontend tests,
   dependency audits, workflow lint, production builds, Python distributions,
   Docker image checks, and the deterministic offline demo.
5. Run the canonical L1 aggregate report without submitting traffic. Record
   only redacted aggregate counts, observation span, token coverage, failure
   state, human-review state, and the resulting readiness decision.
6. Merge the release-candidate pull request only after all six CI jobs pass,
   then require the same jobs to pass on `main`.

Do not inspect or copy `.env`, Railway Variables, database credentials, model
API keys, production messages, prompts, or conversation identifiers. Public
evidence must not contain deployment IDs, service IDs, private hostnames,
maintainer workstation paths, or Railway origins.

## Public release transaction

After explicit maintainer approval to publish, perform the following sequence
without unrelated changes:

1. Update `CHANGELOG.md` from `Unreleased` to `[0.1.0] - YYYY-MM-DD`, update
   pre-release status text if needed, and verify the final release commit after CI.
2. Re-run the redacted current/history audits and verify the exact `main`
   commit that will be released.
3. Create and push an annotated `v0.1.0` tag at that exact commit.
4. Publish the prepared GitHub Release while the canonical repository is still
   private. Do not attach local wheels, sdists, `.next` output, images, logs,
   or environment files.
5. Change only the canonical repository visibility to public. The private
   archive remains private.
6. Immediately enable GitHub private vulnerability reporting and a `main`
   ruleset requiring the six CI jobs. Keep force pushes and branch deletion
   disabled.
7. From a credential-clean temporary directory, clone the public repository
   without authentication and verify README, LICENSE, SECURITY, release/tag,
   locked installation, tests, build, and the offline demo.
8. Confirm the repository exposes no Railway URL and that the public GitHub
   source release is the only published artifact.

The public repository may enable Issues. Wiki, Projects, and Discussions remain
disabled for `v0.1.0`. The homepage remains empty because there is no approved
public interactive demo.

## Rollback

If a public-only validation fails, immediately return the canonical repository
to private visibility. Do not rewrite history, delete the private archive,
rotate unaffected credentials, or weaken a gate to make the release pass.
Keep the tag and release private, fix the defect through a reviewed pull
request, rerun the complete preflight, and restart the public transaction.

If any audit finds a real credential, stop the release and rotate it before
further investigation. History rewriting or tag deletion requires separate,
explicit authorization because it changes published provenance.

## Evidence and completion

Release evidence records commands, aggregate results, commit and workflow
references, visibility state, and anonymous reproduction results. It never
records matched secret values or private infrastructure identifiers.

`v0.1.0` is complete only when the canonical repository and GitHub Release are
public, anonymous reproduction passes, Apache-2.0 is visible, private
vulnerability reporting and the `main` ruleset are enabled, and L1 is still
accurately described as shadow-only unless its independent policy gates have
passed.
