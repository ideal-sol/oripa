# AGENTS.md

For OLD Test pre-merge migrations follow the OLDFAST-MIG-20261215 runbook below. Retain the allocation lock and receipts, review SQL against existing writers and use forward fixes. Never give branch PHP the operator connection.

After host acceptance use `oldtest-mode fast` on the existing OLD Test URLs for ordinary pre-PR browser review. Formal and Fast share test data. Use `oldtest-mode formal` for provider checks and recovery. Follow `docs/operations/deployment/old-test-fast-preview.md` for migration and session boundaries.

## Purpose

This file governs Codex work in the `ideal-sol/oripa` Platform Repository.

Keep this document concise. Detailed product, architecture, migration, release,
and security decisions belong in the finalized documents and ADRs listed below.
Directory-specific rules may be added by later tasks without weakening this file.

## Project

- Oripa V2 is a package product distributed separately to each customer site.
- Each customer receives a fully independent environment and release lifecycle.
- The Platform Repository is `ideal-sol/oripa`.
- Laravel is the modular-monolith system of record for business behavior.
- Storefront, Admin, Public API, Admin API, and Webhook are separate
  responsibility and HTTP surfaces even when deployed from one product source.
- V1 code and specifications are behavioral references, not the V2 architecture.

## Specification Priority

Resolve conflicts in this order:

1. Latest explicit human decision
2. `docs/architecture/V2_CODEX_GIT_CI_GOVERNANCE_FINAL_REV3_2026-08-30.md`
3. `docs/architecture/V2_RELEASE_GATES_FINAL_REV2_2026-08-30.md`
4. `docs/architecture/V2_AUTONOMOUS_GITHUB_OPERATIONS_ADR_FINAL_REV1_2026-08-30.md`
5. `docs/architecture/V1_TO_V2_MIGRATION_PLAN_FINAL_2026-07-22.md`
6. `docs/architecture/V2_PACKAGE_VERSION_COMPATIBILITY_POLICY_FINAL_2026-07-22.md`
7. `docs/architecture/V2_IDENTITY_AUTHORIZATION_SECURITY_BASELINE_FINAL_REV1_2026-07-22.md`
8. `docs/architecture/V2_DATA_POINT_PAYMENT_BASELINE_FINAL_2026-07-22.md`
9. `docs/architecture/API_V2_AND_STOREFRONT_CLIENT_CONTRACT_FINAL_2026-07-21.md`
10. Approved feature ADRs
11. V1 specifications and implementation as behavioral references

The current finalized V2 authorities are committed under `docs/architecture/`.
Use `docs/architecture/README.md` as the architecture reading index.

The 2026-07-22 and 2026-07-23 Governance, Release Gates, and GitHub Operations
files are superseded historical documents. Do not apply their human-only PR
approval, human-only merge, mandatory Code Owner review, disabled auto-merge,
or universal Issue, Worktree, Task Policy, and exact-path ceremony decisions.

Do not use the non-revision Identity/Authorization/Security document. Only the
`REV1` filename above is authoritative.

Context-only handoff documents do not override finalized documents or the
latest explicit human decision.

## Codex Roles

### Platform Codex

Platform Codex owns changes to:

- Laravel modules and shared domain behavior
- PostgreSQL schema and migrations
- Public, Admin, and Webhook APIs
- OpenAPI contracts and generated contract artifacts
- Admin application
- Authentication, authorization, sessions, MFA, and audit controls
- Point, payment, refund, chargeback, draw, inventory, and prize behavior
- The thin Storefront Client contract
- Site schema and Storefront testkit
- Infrastructure, CI, release, compatibility, and version policy

Platform Codex may implement, test, commit, push, create and ready a PR, inspect
CI, create fixed-head self-review evidence, squash merge, clean task branches
and worktrees, synchronize `main`, and manage approved GitHub Rulesets,
settings, workflows, environments, deployments, releases, and tags.

Platform Codex must satisfy every applicable gate and must not bypass CI,
direct-push `main`, force-push, update Archive refs, or move/delete Stable Tags.
Initial commercial Production GO and legal, accounting, and undecided provider
judgments remain human decisions.

### Site Codex

- Site Codex works only in its assigned customer Site Repository and paths.
- Site Codex must not modify the Platform Repository directly.
- Platform changes required by a Site must be raised as a Platform Change
  Request and handled by Platform Codex.
- Site Repository, credentials, deployment access, and customer data must not be
  shared with another Site Codex.

## Core Invariants

### Change Lanes

- Every Change and PR declares exactly one of `Lite Maintenance`, `Standard Change`,
  or `Strict Change`, plus Application Runtime Activation as `none`, `deferred`,
  or `immediate`. A Task Policy or Issue, when used, declares the same values.
- Codex may escalate `Lite Maintenance` to `Standard Change` or `Strict Change`,
  and may escalate `Standard Change` to `Strict Change`. Codex must never lower
  a Lane. Missing, invalid, or unclassifiable metadata and paths fail closed.
- `Lite Maintenance` is limited to low-risk presentation work such as wording,
  CSS, layout, icons, display order, filter defaults, and light UI use of an
  already accepted value or existing API. Workflow/CI, dependencies/lockfiles,
  schema/migrations, Auth/Session/CSRF/MFA/email-verification core, Payment,
  Coin/Point, Draw/Inventory, secrets/credentials, Production, deployment,
  network, security boundaries, and immutable history require `Strict Change`.
- `Standard Change` covers ordinary Admin UI logic, non-destructive API and
  additive contract changes, and only bounded Shared Preview data maintenance
  that satisfies the canonical Governance criteria.
- `Strict Change` retains every current Required Check, security requirement,
  and self-review freshness requirement. GOV-017 itself remains governed by the
  pre-GOV-017 Strict gates through merge.
- Lite and Standard self-review is valid while the reviewed final head remains
  unchanged and all evidence fields pass; elapsed time alone does not expire it.
  Strict self-review retains the configured current freshness window.
- Ruleset bypass is prohibited for ordinary acceleration. It is limited to an
  emergency, GitHub/CI outage, or explicit Human approval and must be separately
  evidenced. Codex must never infer bypass authority.

### Engineering Safety Strict / Git Lite

- The default lifecycle is `1 Change = 1 Branch = 1 PR`.
- Create an Issue only when coordination, durable follow-up, or a pending
  decision requires one.
- Create a dedicated Worktree only for parallel work or required isolation.
- Use a Task Policy or exact `allowed_paths` only when scope risk, a privileged
  operation, or explicit Human direction requires it.
- Acquire a Source Lock only for a real semantic or file-level collision risk.
- Acquire and retain the Migration Allocation Lock for every migration
  reservation or creation.
- A small directly necessary CI/Git blocker may be fixed in the same PR only
  when Security, permissions, protections, tests, and domain safeguards are not
  weakened. Re-run every head-dependent gate on the new final head.
- Do not create a repeating `Task -> GOV -> Task -> GOV` chain for such a bounded
  blocker.

### Site Isolation

- Every Site has independent servers, database, Redis, object storage, secrets,
  providers, backups, deployment, and observability boundaries.
- Do not use a shared database, shared runtime, or `tenant_id` multi-tenancy.
- Do not share User, Admin, payment credentials, storage keys, or backup data
  between Sites.

### Domain Authority and Transactions

- Draw selection, point accounting, wallet/lot accounting, inventory, and
  payment decisions are implemented in Laravel only.
- Storefront and Admin must not contain lottery or accounting authority.
- Draw, point consumption, wallet/lot mutation, inventory, `sold_count`,
  `won_count`, results, and acquired prizes are committed in one transaction.
- Use cryptographically secure randomness and the approved probability model.
- Never allow wallets or point lots to become negative.

### Point and Payment

- One paid point equals one JPY.
- Paid points do not expire.
- Consume free points before paid points; consume paid lots FIFO.
- Points granted as a purchase bonus are free points.
- Refunds and chargebacks are recorded and processed as adjustments.
- Payment provider behavior must follow an approved provider contract.
- Mock payment must never be enabled in Production.

### Identity and Authorization

- User and Admin are separate realms with separate guards, cookies, and sessions.
- Admin MFA is mandatory.
- Password length is 8 through 128 characters.
- Owner, Admin, and Operator permissions remain explicit and auditable.
- Owner may self-approve an Owner-initiated paid-point manual adjustment.
- Security-sensitive operations require the approved re-authentication and audit
  controls; do not infer missing policy.

### API and Storefront

- Public API v2 is contract-first and separate from Admin and Webhook APIs.
- Use the thin `@oripa/storefront-client`; do not build a large Storefront SDK.
- Storefront code must not directly fetch `/api/v2` outside the approved client.
- Do not expose Admin, provider, probability-internal, secret, or infrastructure
  data through Public contracts.

## OLD Test Speed Priority

- Use `oldtest-deploy` for OLD Test and retain Canonical for recovery. Start
  only on an explicit deployment request. Check the current protected adoption
  record against the reviewed entry and registry before choosing the authority.
  After administrator enrollment, ordinary merged feature releases use the
  limited deployer and the revocable standing policy. The operator needs no
  individual GO or server login. The [runbook](docs/operations/deployment/old-test-deploy.md#ordinary-feature-deployment)
  defines exceptions, receipt renewal, resumption, measurements and handoff.
- Minimize total elapsed time from investigation through Runtime activation and
  Technical PASS, including preparation, dependency/artifact checks, Canonical
  Prepare/dry-run, switch, health/acceptance, HOLD, fixes, re-preparation, Human
  clarification, recovery, and retries. Optimize completed Technical PASS, not
  merely GO READY or verification duration. Omitting necessary checks and causing
  HOLD or rework violates this priority.
- Treat all OLD Test data as test data, distinct from commercial Production data.
  Do not add Production-equivalent reviews, audits, or protections. Preserve all
  existing Governance, Canonical Release Gate, Required Checks, Source/Artifact
  Identity, Security Gate, and applicable operation-specific authority.
- Reuse applicable successful artifacts, CI, verification evidence, and proven
  Canonical procedures after confirming validity and identity. Avoid redundant
  builds, tests, manual CI reruns, and additional audits; prefer focused checks.
- Before Canonical Prepare or Runtime GO, use source differences, Runtime scope,
  and prior HOLD history to select sufficient relevant checks, preferably
  read-only. Consider Source/Tree/Artifact/Image identity, Candidate/Envelope
  validity/reusability, Executor Task/service support, Compose/container ENV,
  Docker inspect Mounts ordering, Storefront dependency ownership/readability,
  systemd unit/User/Port, Client/Testkit/API Contract compatibility, Migration
  Ledger/planned application, and Worker/Timer preservation/recovery. Audit only
  relevant items; prefer a small preflight that prevents HOLD over repeated
  recovery.
- Identify root causes and impact together; batch minor fixes within approved
  scope, focused verification, and re-preparation to permit one fresh
  Candidate/Envelope generation where possible. Confirm mandatory conditions
  before switching Runtime and consolidate related required Human approvals.
  Avoid one-at-a-time HOLD cycles, new frameworks, or large Executor redesigns.
- Preserve Human-approved feature switches, payment Provider, ENV, Workers,
  Timers, and operating state according to measured state and latest Human
  instructions. Never infer authorization for Runtime/ENV changes, migrations,
  or financial operations, or disable a Canonical gate to avoid HOLD.

## Task Start Procedure

For NEW Production, both the directing ChatGPT session and the executing
Platform Codex must start from the
[Canonical Release Runbook](docs/operations/deployment/new-production-canonical-release-runbook.md)
and the latest Production state handoff. Use its stage order, scope rules and
handoff format across operator, model and session changes.

1. Use one Change, one branch, and one PR. Add conditional controls only when
   their risk criteria require them.
2. Read this file and every applicable nested `AGENTS.md`.
3. Re-read the finalized V2 documents relevant to the Task.
4. Confirm Repository root, `git status`, current branch, HEAD, and Remote refs.
5. Confirm Change ID, Risk, base SHA, actual scope, forbidden areas, and tests;
   confirm Issue and exact allowed paths only when used.
6. Confirm Lane and Application Runtime Activation before implementation.
7. Stop if the worktree contains an unrecognized change or the Remote moved.
8. Use a dedicated Worktree for parallel work or isolation; otherwise use a
   clean task branch without disturbing another active Change.
9. Do not infer undecided provider, legal, security, or accounting behavior.
10. Do not use Production secrets, credentials, or real-user PII.
11. Record work in `worklogs/new_ver_main.md`, the PR, and the Issue when one
    exists.
12. Fix the PR head SHA before review and merge.
13. Require lane-valid machine-readable self-review evidence for that exact head.
14. Merge only after all available required checks and applicable local tests
    pass with no SEV-0 or SEV-1 finding.
15. Squash merge through the approved GitHub App wrapper, then verify `main`,
    clean the Remote/local task branch, and remove a dedicated Worktree only when
    one was created.

The latest human decision adopts the GitHub PR and `worklogs/new_ver_main.md` as
records, plus the GitHub Issue when one is used. Keep every record free of
secrets and PII.

## Git and Command Prohibitions

Do not run or perform:

- `git reset --hard`
- `git clean -fd` or `git clean -fdx`
- `git checkout -- .`
- `git restore .`
- direct `git push origin main`
- force push or history rewriting of shared refs
- moving or deleting stable tags
- creating a Stable Tag before the Release Gate passes
- deleting or overwriting Archive refs
- `docker system prune -a --volumes`
- direct Production database operations or arbitrary Production SQL
- Production migrations outside the NEW Production runbook's approved, restricted one-shot path.
  This exception requires separate adoption and provisioning of that path and
  Human GO for the pinned release. Documentation grants no execution access.
- builds on Production servers
- displaying, logging, committing, or copying secrets
- bypassing required checks, scope validation, or fresh self-review
- weakening tests or assertions to obtain PASS
- autonomous commercial Production GO, legal, accounting, or provider decisions

Destructive commands require an explicit approved task even outside Production.
Never weaken a security control to make a check pass.

Platform Codex currently runs as root, and human approval permits access to the
GitHub App credential files. That approval does not permit outputting secret
values, recording them in the Worklog, storing them in the Repository, placing
them in process arguments, or persisting them in Git configuration.

## Public Repository Policy

- The Repository is currently Public under a GitHub Free Organization.
- Public status is an explicit human override of the former private-by-default
  policy.
- Never commit Production secrets, customer information, PII, payment
  credentials, private provider configuration, or non-public infrastructure
  details.
- Treat every committed file, Issue, PR, log, and artifact as publicly readable.
- If public-safe disclosure is uncertain, stop and request human review.

## Verification

- Run the checks required by the Change, any Issue used, and the applicable
  Release Gate.
- Keep executed, passed, failed, and not-run tests separate.
- Keep migration creation separate from migration application.
- Keep implementation, commit, push, Staging, and Production status separate.
- Do not claim Browser/E2E or visual verification unless it was executed.
- Documentation-only tasks do not imply Backend, Frontend, Build, or E2E PASS.
- Review changed paths, generated files, binary files, submodules, secrets, PII,
  and contract impact before commit and push.
- Revalidate the current GitHub PR head, changed paths, checks, mergeability, and
  self-review evidence immediately before merge.
- A changed head invalidates prior review evidence.
- Before GOV-009, require all available local validation and emitted GitHub
  checks. After GOV-009, require `policy-gate`, `quality-gate`,
  `security-gate`, `integration-gate`, and `ci-gate`.

## Completion and Reporting

Codex completion is a gate-compliant squash merge followed by Remote/local
branch cleanup, cleanup of any dedicated Worktree and selected locks, and local
`main` synchronization.

At completion, report:

- Issue or `none`, and Risk
- branch, worktree mode, base SHA, commit SHA, and Remote SHA
- changed files and explicit out-of-scope areas
- tests/checks run, PASS/FAIL, and tests not run with reasons
- migrations created and migrations applied
- API, database, auth, point, payment, draw, and infrastructure impact
- known risks, unresolved decisions, and rollback notes
- PR URL, self-review evidence, check summary, merge actor, and squash SHA
- Remote/local task branch and any dedicated Worktree cleanup
- local and Remote `main` equality
- Lane, Activation mode, Task elapsed time, CI wait time, Check rerun count,
  Build count, Runtime Activation count, and Human wait time

GitHub Approval and Code Owner Review are not required merge gates. Platform
Codex may create a new Stable Tag or Release only after its Release Gate passes;
it may never move or delete a Stable Tag. Initial commercial Production GO
remains human-only.
