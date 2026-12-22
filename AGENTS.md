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

Within the Human-authorized scope and stopping point, Platform Codex handles
implementation, validation, GitHub App delivery and approved GitHub, release
and deployment operations. Ordinary feature work stops at a verified Draft for
Human review. Require explicit merge GO after review unless an explicit advance
delegation still covers the operation. Merge grants no deployment authority.
See Governance § Change Lifecycle before advancing a PR.

Initial commercial Production GO and unresolved legal, accounting, security
and provider decisions remain Human-only.

### Site Codex

- Site Codex works only in its assigned customer Site Repository and paths.
- Site Codex must not modify the Platform Repository directly.
- Platform changes required by a Site must be raised as a Platform Change
  Request and handled by Platform Codex.
- Site Repository, credentials, deployment access, and customer data must not be
  shared with another Site Codex.

## Core Invariants

### Change decisions

- Use `1 Change = 1 Branch = 1 PR`. Declare Risk (`R1`–`R4`), one Lane and
  Application Runtime Activation (`none`, `deferred` or `immediate`) consistently
  across the PR and any Issue or Task Policy. Codex may raise Risk or Lane,
  never lower either. Invalid or missing metadata and unknown paths fail closed.
- Use Governance § Risk-based Change Lanes and the changed-path minimum.
  Limit `Lite Maintenance` to low-risk presentation and `Standard Change` to
  ordinary Admin UI logic, non-destructive APIs, additive contracts and
  qualifying Shared Preview data maintenance.
  Use `Strict Change` for workflow/CI, dependencies/lockfiles, schema/migrations,
  identity and session core, payment, points, draws, inventory, secrets,
  Production, deployment, network, security boundaries and immutable history.
- Select conditional controls under Governance § Canonical Change Unit. Always
  acquire and retain the Migration Allocation Lock for reservation or creation.
  Follow the GitHub App wrapper's temporary policy requirements for writes.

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

1. Read this file and applicable nested `AGENTS.md` files. Use the architecture
   index to consult relevant finalized sections for the affected domains.
2. Confirm Repository root, status, branch, HEAD, Remote refs and latest
   protected `main` full SHA. Preserve other work and locks. Stop on unknown
   changes, unexpected Remote movement or unresolved conflicts.
3. Confirm unique Change ID, Risk, Lane, Activation, authorized scope, exclusions,
   stopping point and tests. Follow Governance § Change Lifecycle. Stop before
   exceeding authority or acting on an undecided policy. Use no Production
   secrets, credentials or real-user PII.
4. For a directly necessary CI/Git fix, apply Governance § Engineering Blockers
   in the Same PR. Never weaken safeguards or expand the approved scope.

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
values, recording them in logs, storing them in the Repository, placing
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

## Verification and handoff

- Select local validation and check reuse under
  [CI operations](docs/operations/ci/README.md#validation-and-reuse). Require
  all five contexts to succeed on the final head in every Lane (`policy-gate`,
  `quality-gate`, `security-gate`, `integration-gate`, `ci-gate`).
- Require machine-readable self-review for that head under Governance
  § Self-review Evidence. Do not merge while required gates fail or SEV-0/1
  findings remain open. Correct in-scope failures and renew affected evidence
  under Governance § Change Lifecycle. Hold on unresolved blockers.
  Never infer Ruleset bypass authority or use bypass for acceleration.
  See Governance § Repository and GitHub Safety for exceptions and evidence.
- At the authorized stop, record results and remaining work per Governance
  § Completion and Audit. With merge authority, revalidate § Merge Gate
  immediately before GitHub App squash merge. Verify tree equality and zero
  content diff, then complete cleanup. For image reuse consult Governance
  § Reviewed Tree Authority. Require the applicable Release Gate before
  creating a Release or Stable Tag, or activating Runtime.
