# Platform CI operations

## Validation and reuse

Before first push and after each fix, use the actual diff, affected dependencies,
known failures and existing checks to choose local validation likely to catch
regressions early. Include required domain, Issue and release checks. Investigate
failures together and repeat affected checks. Local results and GitHub checks
serve separate purposes. Neither replaces the other.

- Reuse CI only for the same head, still-valid base and applicable inputs,
  using the latest authoritative results. Resolve missing, conflicting or
  superseded results before relying on them.
- Reuse a local result only if its target, dependencies, execution conditions
  and evidence remain valid. Rerun when equivalence is uncertain.
- For Builds and Artifacts verify applicable source SHA, tree, immutable digest
  or image ID, OCI revision, provenance and validity under
  [Reviewed Tree Authority](../../architecture/V2_CODEX_GIT_CI_GOVERNANCE_FINAL_REV3_2026-08-30.md#reviewed-tree-authority)
  and the relevant release rules. A new head invalidates prior head-dependent
  checks, evidence and Build authority for Activation. Matching files alone
  cannot restore that authority.

## Required checks

Every Lane on `main` and `release/**` requires success in all five contexts
established by GOV-009 and retained by GOV-017.

- `policy-gate`
- `quality-gate`
- `security-gate`
- `integration-gate`
- `ci-gate`

No required context may be missing, skipped, cancelled, pending or bypassed.
`ci-gate` checks the first four results and the expected ARM64 disposition.
`policy-gate` resolves Lane. Missing or invalid PR metadata, unknown changed
paths and declarations below the path minimum fail closed. Push and manual
events without PR metadata use Strict.

### Internal jobs and Fastpath

Use the current [workflow](../../../.github/workflows/platform-ci.yml) and
[execution plan](../../../scripts/ci/platform_ci_plan.py) for the exact event,
base, head, tree, Lane and Activation. The [CI Fastpath](platform-ci-fastpath.md#execution-and-evidence)
selects internal work. It preserves all five Required Checks.

- Lite retains focused quality, added-diff secret scanning and targeted UI
  confirmation when applicable. Standard retains normal quality and security
  checks and affected-domain verification. Strict retains the canonical change
  model and all applicable security and integration requirements.
- Require success for every selected job. Accept a skip only where the workflow
  and validated plan exclude the work. `UNKNOWN` requires execution. Never
  infer exclusion from Lane or a document filename. Investigate unexpected
  omissions or result mismatches.
- `integration-gate` verifies the plan and integration results, including
  `quality-gate` success. For ARM64, `APPLICABLE` and `UNKNOWN` require
  success and `NOT_APPLICABLE` requires skipped.

CodeQL and Dependency Review remain available workflows but are not Required
Check contexts for Lite unless a higher Lane or another policy requires them.

## Quality gate

As selected by the plan, the quality job validates PHP syntax,
Composer manifest/lock consistency,
the Root V2 Workspace and independent Legacy lock installations, V2 Admin
typecheck/lint/build, Legacy typecheck and approved ESLint fingerprints, JSON, XML,
YAML, TOML, Public／Admin／Webhook OpenAPI 3.1.1、deterministic Bundle、
Breaking Change、`@oripa/storefront-client`の生成差分／Typecheck／Lint／Build／
Unit Test、generated tracked output、whitespace。

The V1 ESLint baseline contains eight errors and one warning. When selected, CI
collects fresh ESLint JSON and compares exact fingerprints. New fingerprints,
including changed severity, rule, message, or location, fail. Missing approved
findings are resolved improvements and do not fail; the summary reports current,
known, new, and resolved counts. The baseline does not apply to V2 paths.

`QUALITY-002` removed the expired V1 backend failure baseline after updating the
two `AdminPaymentApiTest` fixtures with the required payment-origin point lots
and wallet state. The integration job now requires the complete backend suite
to exit successfully; no backend test failure is allowed or renewed.

## Security gate

The security job performs high-confidence secret and dangerous-path scans,
workflow permission and action-pin checks, credential-bearing remote detection,
dangerous workflow command checks, `.codex` safety checks, and Composer/pnpm
audits.

Every normal CI runs fresh `composer audit --locked`, workspace `pnpm audit`,
and legacy `pnpm audit`, plus `--prod` audits for both pnpm scopes. The general
Composer and legacy pnpm baseline arrays are empty. A dependency-changing PR
with an unapproved finding is blocked. When exact base/head dependency bytes
match, fresh unapproved findings instead produce
`PASS_NO_PR_INTRODUCED_DEPENDENCY_REGRESSION` for Development and
`HOLD_UNAPPROVED_FINDING` for the current security posture. Findings remain
visible and require security maintenance. Missing identity never means NONE.
Lock consistency and Dependency Review remain enforced.
Malformed, incomplete, unavailable, or lock-inconsistent audit results fail
closed. Raw command statuses must agree with parsed findings; an unexplained
nonzero status cannot pass. Fresh lint likewise requires a valid complete report
and a consistent exit status.

Both advisory and ESLint baselines use schema `1.1`. Required management fields
are `owner`, `reason`, `tracking_task`, and `removal_condition`. Fixed expiry and
seven-day renewal are removed: time passage alone never fails these baselines.
There is no mandatory monthly or scheduled review, nor a replacement date field.
New baseline allowances require separate Human review; resolved entries may be
removed after fresh evidence confirms improvement. Reports never authorize
automatic baseline expansion, suppression, or weakening a severity threshold.

### Human-approved exact dev-tool exception

The dedicated `approved_dev_tool_advisories` field in schema 1.1 records Human
approval for `GHSA-vfj7-8cjw-p6xm`, `braces@3.0.3`, High, with approved
`patched_versions` equal to `<0.0.0`. The generic Composer/pnpm arrays and
Dependency Review broad allowlist remain unchanged. Only these paths qualify:

- Workspace: `apps__admin>eslint-config-next>@next/eslint-plugin-next>fast-glob>micromatch>braces`.
- Legacy: `.>eslint-config-next>@next/eslint-plugin-next>fast-glob>micromatch>braces`.

The validator checks `eslint-config-next` in `devDependencies`, absent from
runtime/optional/peer dependencies, in `apps/admin/package.json` and
`legacy/v1-frontend/package.json`. A runtime finding never receives this
exception. All audit exit statuses must agree with parsed findings, including
unchanged-dependency findings. Do not rely on the audit
service's `dev` flag alone to prove dependency scope.

The explicit `security_fingerprint` must exactly match: advisory numeric ID,
GitHub advisory ID, package, severity, vulnerable/patched versions, CVE, CWE,
and CVSS score/vector. Source, audit record ID, locked version and both paths
are also exact-bound; dev-only proof and zero production-only findings remain
mandatory. A newly available fix, changed risk fingerprint, package/version/path,
additional exposure or advisory fails closed.

`informational_metadata` is evidence only. References, overview, title,
created/updated timestamps, attribution, access labels, recommendation text
and other descriptive fields do not participate in the blocking fingerprint.
Description-only changes do not invalidate an otherwise exact approved exception.
Missing or malformed security-relevant fields still fail closed.
No runtime finding receives this dev-tool exception. The original posture
requires zero unapproved findings for PASS_APPROVED_POLICY. For Platform
step 3 only, use the separate candidate decision below. A Development
merge result cannot satisfy that proof.
The V1 baseline cannot authorize unapproved V2 findings.

Advisory disappearance is resolved/non-blocking even if the exception metadata
remains; no renewal is required. Security summaries expose actual findings,
approved exact exceptions and unapproved findings separately for both scopes,
plus the distinct advisory count. An excepted finding is never reported as zero.

### Platform Production dependency decision

After merge, the OLD Platform operator runs
[production_security.py](../../../scripts/ci/production_security.py) at step 3
of the [NEW Production runbook](../deployment/new-production-canonical-release-runbook.md).
Use a clean checkout of the verified current protected main, including this
policy. Record that SHA separately from the issuing workflow SHA and Runtime
Source. Run on the trusted OLD side, outside CI, with private output.

```sh
python3 -I -B scripts/ci/production_security.py "$release" "$source_checkout" "$verified_zip"
```

Use the exact ordinary approved Platform squash checkout and intact formal
ZIP. First verify the Source, reviewed tree, checks, issuing workflow, Run,
Attempt, Artifact ID, GitHub digest, retention, provenance and actual images
under the existing ARM64 procedure. The operator checks protected main before
and after replay. This command does not replace those checks or independently
authenticate GitHub. It verifies archive bytes, Git ancestry, both source
authorities, the dependency fingerprint and checked-out bytes. A baseline
difference requires separate review. Derived payloads are outside this path.

#### Evidence custody and replay

Use the existing private OLD evidence boundary, under the evaluator's fixed
`platform-security` root. This is a read-only consumer. No operation here
enrolls a publisher, grants a permission or issues a decision. The candidate,
PR, CI, caller and Shadow cannot select an approval file, supply message
content or set the clock. Use only the existing trusted collectors and
management side of the Human handoff. Files must be private root-owned regular
files with a single link and protected ancestors. The evaluating process must
have read-only access to the management and Human event trees, including their
directories. Even a root operator with write access there gets no acceptance.
Use an existing trusted read-only handoff if available. Otherwise leave the
decision on HOLD pending a separately authorized custody arrangement. Never
copy arbitrary data into a read-only directory for this purpose. Checks assume the
trusted host and administrators. They do not authenticate a Human. If custody,
original conversation evidence, current cancellation state or segregation
from the submitting party cannot be established, **hold**. Never reconstruct
receipts from examples, an operator's typed JSON, PR text or a digest alone.

1. The OLD Platform operator repeats the five normal CI audit commands against
   the fixed source in isolation. Retain raw output, exit values and original
   CI separately. Publish the latest verified observation atomically as
   `observations/<release>/current.json` in the protected handoff. The fields
   are `issuer=old-platform-step3`, UTC `observed_at`, `control_sha`, `target`,
   `dependency_fingerprint` from canonical change classification, `audits`,
   `statuses` and `reviews`. Use parsed raw reports and integer exits keyed by
   `composer`, `workspace-pnpm`, `legacy-pnpm`, `workspace-prod`, `legacy-prod`.
   Bind the target to repository, site, release, actual use_scope, source_sha,
   tree_sha, workflow_sha, run_id, attempt, artifact_id and artifact_digest
   (GitHub sha256 form). Invalidate stale observations before recollection.
   Never substitute a prior successful observation on failure.
2. Start with an empty reviews map. Use each output finding_key to attach its
   independent current impact review and repeat the check. Include execution_path,
   reachability (UNREACHABLE or BOUNDED), external_input (NONE or CONSTRAINED),
   exploitation (NO_KNOWN_EXPLOITATION), impacts for auth, secrets,
   personal_data, payment, points and draw (each NONE or BOUNDED), defect
   (SEV-2 or SEV-3), evidence, rationale, mitigation, owner and tracking.
   Verify evidence, effective controls and the durable follow-up in person.
   Unknowns, serious residual impact or credible abuse must remain on hold.
   Follow the Defect Gate and create an Issue when required. Only Low and
   Medium (including moderate) may receive a limited disposition.
3. Present the full terms and their subject digest to the existing Human
   decision maker. Management verifies one matching original Human message,
   including scope and an explicit UTC expiry chosen for this decision.
   The exact message is
   `ACCEPT PLATFORM DEPENDENCY <release> <subject> UNTIL <expires_at>`.
   The protected original event at `human-events/<event_id>.json` contains
   type user_message, event_id, actor, timestamp, reference and message.
   Retain it exclusively and read it back. A general GO cannot supply it.
4. Release management checks current validity against the original event and
   any later withdrawal, cancellation, termination or scope change. Publish
   the current inventory atomically at `management/<release>/current.json`
   with issuer release-management, observation_digest, checked_at and decisions.
   Each entry has subject, event_id, actor, decided_at, expires_at and state
   ACTIVE or REVOKED. Withdrawals invalidate the active entry immediately.
   If both states appear for the same subject, hold that finding with
   `DECISION_STATE_CONFLICT` and exclude it from the accepted count.
   Entry order and `decided_at` cannot establish withdrawal order. A different
   subject's withdrawal does not cancel a valid decision. Apply the same
   check before returning and hold on any inventory change (`DECISIONS_MOVED`).
   Preserve history separately. A new observation needs a current inventory
   check, not another Human decision for unchanged valid terms. Use
   `records.digest(value, None)` for canonical digests. The register and
   underlying event are checked again before returning. Recheck at use.
5. Keep the sealed result private with the evidence. Compare dispositions
   by finding_key and subject against the prior report. Subject binds identity,
   exposure path, dependency scope, advisory facts, assessment and tracking.
   Additional findings need their own disposition. Changed terms, severity,
   exploitation, expiry, revocation or a different candidate cannot inherit
   acceptance. A disappeared finding consumes no approval. Time alone does
   not trigger a rebuild or impose a renewal period on the general baseline.

| Synthetic case | Original posture | Production dependency result | Unfixed accepted / remaining holds |
| --- | --- | --- | --- |
| Clean | PASS_APPROVED_POLICY | PASS | 0 / 0 |
| Single moderate, missing decision | HOLD_UNAPPROVED_FINDING | HOLD | 0 / 1 |
| Same candidate, verified limited decision | HOLD_UNAPPROVED_FINDING | PASS_WITH_TRACKING | 1 / 0 |
| Same candidate plus a new unreviewed Low | HOLD_UNAPPROVED_FINDING | HOLD | 1 / 1 |
| Expiry, revocation or changed exposure | HOLD_UNAPPROVED_FINDING | HOLD | 0 / 1 |

Exit zero covers only this dependency decision. `ACCEPTED_UNFIXED_TRACKED`
remains in the original counts and requires follow-up. Missing or malformed
inputs fail closed. Required Checks, PR dependency protections, full image
scans, the fixed Critical/High machine gate, all remaining Critical/High
assessments, SEV-0/1 blocks and all other release gates remain independent.
The original Shadow record can still show HOLD. No change to its schema or
authority, no release permission, no automatic Build, activation or GO.

## Canonical change and evidence model (CI-20261007)

`scripts/release/readiness/change.py` owns the source classifier consumed by
Platform CI and the existing Readiness evaluator. This is not another Gate or
another Governance Lane. `NONE`, `PRESENT`, and `UNKNOWN` deltas cover Application,
Dependency, Migration, Contract, Authority, Security Policy, Runtime Config,
API/write path, Tests, Docs and CI Governance. Unknown changed paths, unsupported
file modes, missing dependency inputs and invalid bindings fail closed.

The exact base/head trees enumerate every dependency manifest, Composer lock,
workspace and legacy pnpm lock/importers, workspace config, npm config and patch.
SHA-256 over deterministic path/mode/blob/byte-digest inventories proves byte
equality, including overrides/resolutions inside manifests. Renames, deletion,
new manifests and mode changes cannot disappear from the comparison.

`policy-gate` publishes `canonical-change`; `security-gate` recomputes it at the
exact checked-out PR head and publishes `current-security-posture`, including
all findings, package/version/path, severity, approved status, runtime scope,
audit input digest and observation time. Unavailable/malformed audits and any
baseline modification fail closed. Audit commands, severity thresholds, exact
dev-tool approval, event-driven baseline management and Rulesets are unchanged.

AUTHORITY_ONLY requires only the two existing approved-source manifests plus
optional tests/docs, and NONE for every runtime/security/governance component.
Record fields and source ancestry are checked locally. The existing read-only
GitHub transport and canonical check-run validator verify the merged source PR,
reviewed tree, source checks and protected-main continuity. Arbitrary manifest
fields or provenance mismatch block. Human authority remains PR review; this
path never authorizes Runtime Activation.

Only the focused cases proven by [Lane policy](../../../scripts/ci/lane_policy.py)
qualify for `AUTHORITY_FOCUSED`. Focused quality runs source-authority,
Readiness and policy tests and structure validation. Fresh audits and the
complete secret scan still run. Other Strict PRs use `NORMAL_STRICT_CI`.
Both paths follow the internal plan above.

Default finding classification is UNCHANGED_DEPENDENCY_SECURITY_POSTURE.
ADVISORY_DB_DRIFT_CONFIRMED additionally requires an exact historical dependency
fingerprint, unchanged historical Security policy, an authenticated successful
Security check and its matching GitHub job/audit log preceding the observation.
`adapters.confirm_advisory_drift` uses the supplied existing read transport;
there is no new credential transport or automatic cross-head PASS reuse.
Without this proof the result remains NOT_PROVEN, never an invented prior PASS.

`compare_evidence` reports component equality and invalidation after resync.
It separately compares PR-specific before/after file inventories: unchanged PR
bytes can be proven even when an upstream addition invalidates the whole
Application component's previous regression evidence.
Authority continuity, Advisory posture and current check inventory always need
refresh. Component equality alone never authenticates earlier regression
evidence: execution reuse remains NOT_PROVEN and falls back to fresh validation.
Readiness consumes the same canonical classification and Security record as
bound handoff facts. Missing Security evidence is UNKNOWN; unapproved findings
are HOLD even when Development checks pass. Readiness remains SHADOW ONLY,
blocking_authority=false, Production Fast Lane disabled, Phase 2 not started,
Promotion NOT_STARTED, with no automatic Human GO.

## Integration gate

The plan selects internal jobs independently. When selected,
`integration-suite` runs the complete backend suite with ephemeral PostgreSQL
and Redis and fails on any test failure. `integration-database` verifies the
required isolated database smoke results. A missing migration delta alone
cannot exclude database checks. `integration-support` covers applicable Legacy
build, Site Template and Compose checks. Keep test services isolated and use
no Production secrets, data or database.

## OpenAPI contract gate

`openapi_contract_gate.py`はRedocly `2.40.0`で3 SurfaceをLint／Bundleし、
Commit済みBundleとの差分を拒否する。Pull RequestではBase SHAの既存Bundleと
比較し、Path／Operation／Response／Schema削除、`operationId`／認証／冪等性／型の
変更、Required Field追加をBreaking Changeとして拒否する。

MIG-030は共通Primitiveと空の`paths`だけを作成する。業務Endpoint、Laravel Route、
業務Operationは後続のContract-first Taskまで検証済み扱いにしない。

## Storefront Client gate

`@oripa/storefront-client`はPublic OpenAPI Bundleだけから
`src/generated/public.ts`を決定的に生成する。`generate:check`は再生成結果と
Commit済みFileのByte差分を拒否し、Admin／Webhook SurfaceをExportしない。
MIG-031時点のPublic API Operationは0件であり、Fake Endpoint Methodは持たない。

対象時に`quality-gate`で生成差分、Typecheck、Lint、Build、
Unit Testを実行し、`integration-gate`はその成功を確認する。
Unit Testは`credentials: include`、Version Header、
Request ID、Timeout／AbortSignal、Idempotency-Key、RFC 9457 Problem Details、
安全なRequestだけのRetry、設定可能なCSRF初期化境界を検証する。

## Local reproduction

```text
python3 -m unittest tests.ci.policy.test_lane_policy
python3 scripts/ci/lane_policy.py --repository .
python3 -m unittest discover -s tests/ci/quality -p 'test_*.py'
python3 -m unittest discover -s tests/ci/security -p 'test_*.py'
python3 -m unittest discover -s tests/db -p 'test_*.py'
python3 scripts/ci/quality_gate.py --repository .
pnpm install --frozen-lockfile
pnpm openapi:test
pnpm openapi:check
pnpm storefront:check
pnpm admin:typecheck
pnpm admin:lint
pnpm admin:build
pnpm --dir legacy/v1-frontend --ignore-workspace install --frozen-lockfile
pnpm --dir legacy/v1-frontend --ignore-workspace typecheck
cd legacy/v1-frontend && pnpm --ignore-workspace exec eslint . --format json
cd apps/api && composer validate --strict --no-check-publish
docker compose config --quiet
python3 scripts/db/v2_database.py validate \
  --repository . \
  --env-file /etc/oripa-v2/dev.env \
  --project oripa-v2-dev \
  --migration-path apps/api/database/migrations-v2
git diff --check
```

Full backend migration/test reproduction requires PHP 8.4 and an isolated
PostgreSQL test database. It must not run against production or an existing
unknown database.
