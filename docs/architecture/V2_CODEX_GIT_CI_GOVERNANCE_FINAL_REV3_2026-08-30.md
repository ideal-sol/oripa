# Oripa V2 Codex, Git, and CI Governance

The 2026-12-22 Human decision retires Fast Preview (`OLDFAST-20261215`)
and the shared OLD Test database exception (`OLDFAST-MIG-20261215`).
Do not apply migrations there before formal merge. Neither Fast nor the
earlier Draft Preview is an authorized deployment or fallback route.

[OLD Test feature deployment](../operations/deployment/old-test-deploy.md#ordinary-feature-deployment)
requires merged source and an explicit OLD Test deployment request. Use
Formal only. Neither CI success nor merge initiates deployment. The Human
checks the browser after Technical PASS. Preserve prior records under the
[Release Gates](V2_RELEASE_GATES_FINAL_REV2_2026-08-30.md#old-test-formal-evidence).

- Document ID: `V2-CODEX-GIT-CI-GOVERNANCE-001`
- Status: **FINAL / Architecture Baseline 3.0 / Revision 3**
- Confirmed: 2026-08-30
- Repository: `ideal-sol/oripa`
- Operating model: **Engineering Safety Strict / Git Lite**

## Supersession

This document supersedes
`V2_CODEX_GIT_CI_GOVERNANCE_FINAL_REV2_2026-07-23.md`. Revision 2 and the
2026-07-22 document are historical evidence only. Their universal Issue,
dedicated Worktree, Task Policy, exact `allowed_paths`, and related Git ceremony
requirements do not govern current work.

The latest explicit human decision remains the highest authority.

## Purpose

Platform Codex and the `ideal-sol-oripa-codex` GitHub App operate the complete
GitHub change lifecycle while keeping engineering and domain safety strict.
Git Lite removes ceremony that does not reduce risk. It does not weaken branch
protection, CI, self-review, migration safety, security boundaries, or reserved
Human decisions.

## Canonical Change Unit

The default lifecycle is:

`1 Change = 1 Branch = 1 PR`

“Task” may be used as an operational synonym for “Change.” A Change has one
Change or Task ID, one fixed base authority, one declared Risk, one Lane, one
Application Runtime Activation mode, and one final PR head.

At start, Codex selects the following controls autonomously. Reassess when
scope, risk, concurrency or instructions change and confirm the result at
handoff and before merge. Required or selected controls are binding.

- **Issue:** create one when coordination, a durable defect/follow-up record, a
  pending Human decision, cross-Change dependency, or post-merge operational
  evidence needs it. Otherwise record `none` in the PR.
- **Dedicated Worktree:** create one when parallel work, isolation, or protection
  of another active worktree requires it. Sequential work may use a clean task
  branch in the normal worktree.
- **Task Policy / exact `allowed_paths`:** use one when Human direction, a
  privileged administrative or release operation, ambiguous scope, or a
  material scope-control risk requires a deny-by-default envelope. Ordinary
  Changes may rely on the exact Git diff and declared changed-file inventory.
- **Source Lock:** acquire one only when concurrent work has a real semantic or
  file-level collision risk. Do not acquire it by default.
- **Migration Allocation Lock:** acquire it before reserving or creating any
  migration identifier. Hold it through the migration Change closeout and
  release it only after the canonical handoff or cleanup. This control is not
  optional for migration work.

Normally omit `Allowed paths` from the PR. When needed, use the scope approved
in advance. Never infer permission from the completed diff. Always list the
exact Git diff under `Changed files`, including deletions. Stop for a scope
decision before exceeding the approved boundary.

Separately, the installed GitHub App wrappers require a temporary Task Policy
for writes. Platform Codex creates and updates it within the authorization
using the [Git wrapper runbook](../operations/codex-access/github-app-git-wrapper.md#status-and-scope).
Bind the exact Change metadata, permitted paths and operations in a root-owned
non-symlink file (mode `0600`). Remove it at closeout. This transport requirement
neither mandates a PR allowlist nor grants additional authority.

## Change Lifecycle

The Human sets scope and stopping point. Codex may suggest that work is minor.
Only the Human can delegate merge, regardless of Lane or diff size. Record the
decision and its limits in the PR. GitHub's zero required approvals and disabled
Code Owner approval do not confer this delegation.

1. Verify the Repository, clean work area, Remote refs and unique Change ID.
   Fix the full SHA of latest protected `main`, Risk, Lane, Activation, scope,
   exclusions, controls and validation. Branch once from that base.
2. Implement within scope. Before commit and push, review the diff, generated
   files, binaries, submodules, dependencies, contract impact, secrets and PII.
   Apply [validation and reuse](../operations/ci/README.md#validation-and-reuse)
   before first push and on fixes. Use the approved GitHub App for delivery.
3. Open a Draft targeting protected `main`. Verify the inventory, applicable
   local validation and all five Required Checks. Perform machine-readable
   self-review on the fixed final head. Correct in-scope failures and renew
   affected evidence. Report unresolved blockers and hold.
4. Unless step 5 applies, ordinary feature work stops here. Confirm Draft, leave
   Ready and auto-merge off and await Human review and explicit merge GO.
   Self-review cannot replace requested Human review.
5. If the Human explicitly authorized completion through merge in advance,
   proceed without repeated approval within its target, conditions and time
   limit. Honor any required review or earlier stop. For unclear, exceeded or
   expired authority, obtain confirmation before the affected operation.
6. With valid authority, re-fetch PR state, head, base, changed paths, controls,
   checks, evidence and mergeability immediately before merge. Apply the Merge
   Gate and squash through the approved GitHub App wrapper without bypass.
   Verify the result and complete closeout. Merge never authorizes deployment,
   migration or Runtime Activation.

Do not switch or repurpose a worktree that contains another active Change. Stop
on an unrecognized local change or unexpected Remote movement.

## Risk-based Change Lanes

Every Change and PR declares exactly one Lane and one Application Runtime
Activation mode. A Task Policy or Issue, when used, declares the same values.
The only Lane values are `Lite Maintenance`, `Standard Change`, and
`Strict Change`. The only Activation values are `none`, `deferred`, and
`immediate`.

Lane order is `Lite Maintenance` to `Standard Change` to `Strict Change`.
Platform Codex may escalate but never downgrade. Missing or invalid metadata,
an unknown changed path, or a changed path whose minimum Lane exceeds the
declared Lane fails closed.

### Lite Maintenance

Lite is limited to low-risk presentation maintenance: wording, CSS, layout,
icons, display order, filter defaults, and light Admin UI that uses an existing
API or a value already accepted by the Backend. Lite requires changed-path
validation, focused verification, added-diff secret scanning, final-head
self-review, and targeted UI confirmation when UI changes.

Lite must not cover workflow/CI, dependencies/lockfiles, schema/migrations,
Auth/Session/CSRF/MFA/email-verification core, Payment, Coin/Point,
Draw/Inventory, secrets/credentials, Production, deployment/network, security
boundaries, or immutable history.

### Standard Change

Standard covers ordinary Admin UI logic, non-destructive API changes, additive
normal contract changes, and bounded Shared Preview data maintenance that meets
the canonical safety criteria. It requires affected-domain tests and normal CI.

### Strict Change

Production, deployment/network, workflow/CI, dependencies/lockfiles, schema or
migration, Auth/Session/CSRF/MFA/email-verification core, Payment,
Coin/Point, Draw/Inventory, secrets/credentials, security boundaries, immutable
history, destructive contracts, and ambiguous or non-rollbackable data mutation
remain Strict. Strict retains all current Required Checks, applicable security
and integration requirements, and the configured self-review freshness window.

Required Check context names remain `policy-gate`, `quality-gate`,
`security-gate`, `integration-gate`, and `ci-gate`. They are not deleted,
skipped, or bypassed to accelerate a Lane.

## Engineering Blockers in the Same PR

A small CI or Git blocker may be fixed in the same PR when it is directly
required for the original Change to pass, is narrowly bounded, and does not
weaken Security, permissions, branch protection, required checks, test
assertions, secret handling, or domain safeguards.

The PR must disclose the blocker, include focused regression coverage, escalate
Risk or Lane when required, and rerun all head-dependent checks and self-review
on the new final head. A broad redesign, unrelated defect, or security boundary
change remains a separate Change.

Do not create a repeating `Task -> GOV -> Task -> GOV` chain for a small safe
blocker that can be resolved and reviewed within the original PR.

## Merge Gate

Every merge requires valid Human authority under Change Lifecycle and the
following conditions, in addition to the Release Gates severity rules.

- one Change ID, one task branch, and one PR targeting protected `main`;
- fixed full base and current head SHAs;
- the declared changed-file inventory equal to the actual Git diff;
- any selected exact scope policy satisfied;
- every Required Check successful without skip or bypass;
- every applicable local validation successful;
- no secret, credential, private key, Production data, or PII candidate;
- applicable migration, contract, authorization, security, financial,
  concurrency, and rollback tests successful;
- exact-head machine-readable self-review evidence;
- zero open SEV-0 and SEV-1 findings;
- no merge conflict or unexpected protected-base movement;
- squash merge selected.

Confirm all applicable controls under Canonical Change Unit. Omit optional
controls only when their selection criteria do not apply. A changed head invalidates all head-dependent
checks, Build authority and self-review evidence. Revalidate on the new head.

## Self-review Evidence

Every Lane requires evidence for exactly the final PR head. While that head
is unchanged and all conditions and evidence fields remain valid, time alone
does not expire Lite or Standard evidence. Strict evidence must also be no
more than 30 minutes old when required. On expiry, repeat the actual review
and issue new evidence. Never refresh only the timestamp. A Draft awaiting
Human review needs no periodic renewal. Recheck freshness before merge.

Evidence records the Change ID, Risk, Lane, Activation mode, base and reviewed
head SHAs, actual changed paths, optional scope-control result, local and GitHub
checks, secret/PII result, domain and migration impact, findings by severity,
UTC creation time and merge recommendation. Match any Task Policy in use.
The technical recommendation grants no authority to advance the PR.

## Reviewed Tree Authority

An application image built from the final reviewed PR head may become Runtime
Activation Authority only in this exact order:

`Final PR Head -> Required Checks PASS -> Fresh self-review PASS -> Build -> Squash Merge -> Head tree == Merge tree -> content diff 0`

The Build input and OCI revision remain the exact final PR head SHA. The image
does not authorize Activation before merge. After squash merge, the PR head tree
and merge commit tree must be identical and a direct content diff must be zero.
The common tree then proves that the reviewed and built bytes are the merged
bytes.

Required evidence for a Reviewed Tree Activation is:

- Final PR Head SHA and Tree SHA;
- Squash Merge SHA and Tree SHA;
- explicit tree equality result;
- explicit content diff result of zero;
- immutable image digest or image ID;
- OCI revision equal to the Final PR Head SHA.

Any changed head, protected-base drift, failed or stale review, image/OCI
mismatch, tree mismatch, or non-zero content diff prohibits Migration and
Runtime Activation with that image. The prior Runtime remains authoritative.

Merge-first Builds from exact protected `main` remain valid. Reviewed Tree
Authority is an additional byte-equivalent path, not permission to build on a
Production server or activate before merge. For documentation/policy-only
Changes with Build count zero, image digest and OCI revision are
`NOT_APPLICABLE`.

## Repository and GitHub Safety

- `main` and `release/**` remain PR-only, linear, protected from deletion,
  direct push, and force push.
- Required approvals remain zero; Code Owner and latest-push approval remain
  off; conversation resolution remains on.
- The GitHub App is not a bypass actor for `main`, release branches, Archive, or
  Stable Tag immutability.
- `archive/v1-current` remains immutable.
- Stable Tags may be created only after the applicable Release Gate and may
  never be moved or deleted.
- Installation credentials remain short-lived, least-privilege, redacted, and
  absent from Repository, Issue, PR, Worklog, command arguments, and Git config.

Ruleset bypass is prohibited for ordinary acceleration. It is limited to an
emergency, GitHub/CI outage, or explicit Human approval and requires separate
bounded evidence. Codex must never infer bypass authority.

## Domain and Production Safety

Git Lite does not relax Site isolation, Auth, Session, CSRF, MFA, Payment,
Coin/Point, Draw, Inventory, Webhook, provider, migration, transaction,
concurrency, rollback, audit, secret, or PII controls. Production migration,
Production data mutation, and initial commercial Production GO remain governed
by their dedicated gates and Human checkpoints.

## Completion and Audit

Use the PR and linked evidence as the Change record. Link the Issue when used.
Keep existing history intact. Routine work requires neither reading nor
appending to `worklogs/new_ver_main.md`. Create no replacement daily log.
Maintain required ledgers, ADRs, deployment records and audit evidence.
Keep all records free of secrets and PII. Summarize key results, holds and
links in chat.

At the authorized stop, record the reason for the change, scope and exclusions,
Risk, Lane, Activation, Issue or `none`, branch, worktree mode, control identities
and dispositions, base, commit and Remote SHAs, changed files and scope result.
Record checks and self-review links, impacts, risks, open decisions and rollback.
Separate passed, failed and unexecuted tests with reasons. Document-only
changes imply no Backend, Frontend, Build or E2E success. Claim browser, visual,
E2E or build results only when performed. Distinguish implementation, commit,
push, merge, migration creation and application, Build, Artifact, Runtime,
Staging and Production. At Draft handoff retain the branch and any dedicated
Worktree and identify outstanding controls and next required authorization.

After authorized squash merge, verify protected `main` contains the result.
Record actor, method and squash SHA. Compare head and merge trees and verify
zero content diff. Hold on discrepancies. Retain applicable Reviewed Tree
evidence. Clean Remote and local task branches and any dedicated Worktree,
close selected controls per their handoff rules, remove temporary policy and
verify synchronized local and Remote `main`. Record cleanup and equality.

Use the existing PR metrics for a stated interval. Report elapsed wall time,
active work and actual CI and Human waits separately. Count overlapping time
once. Count same-head check reruns separately from automatic CI on new heads.
Record Build and Runtime Activation counts. Mark unknown values unmeasured.
Do not estimate, add dedicated measurement work or gate on metrics.
