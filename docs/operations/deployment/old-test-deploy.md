# OLD Test deployment

Start with [Ordinary feature deployment](#ordinary-feature-deployment) for
Formal releases. Do not use Fast or Draft Preview, even for fallback.

## Simple deployment

### One-time OLD Test DB session timezone maintenance

Use `oldtest-deploy db-timezone-utc --prepare --session SESSION --platform-source PR@SHA --contract sha256:DIGEST`
with the admitted API artifact. After the independent Human GO, run
`oldtest-deploy db-timezone-utc --session SESSION`. Keep the proposed registry
separate from the active registry until acceptance. The plan contains the four
previous container IDs, image and configuration digests, the stopped SMS
successor ID, retained recovery references, timer pins and expected final
registry digest. The only environment change is adding `DB_TIMEZONE=UTC`.
Use the admitted API image for member rank and preserve the independent SMS image.

The operator enrolls five fixed private bindings. `utc-preflight` returns stable
identity facts after checking the original worker states, an idle promotion and
delivery window, private-first launch definitions, SMS startup verifier and
rollback assets. It rejects in-flight or ambiguous deliveries. `utc-security`
uses the reviewed `utc_security` authority to project each effect into the native
Gate. Keep the local SMS exception specific to its retained image and bind its
successor ID and both configuration digests into the request. `utc-observe`
checks the selected role, including the new API pins on D4 and UnivaPay and both
F2B consumers. Return after only for the full active and healthy target.
`utc-switch` drains and switches one selected role under the shared lock and
fresh receipt. Its fixed site procedure must call its guard immediately before
each effect, preserve the original SMS and rank containers, and leave all
application switches intact. `utc-finish` verifies HTTP, Basic/TLS, timer
references, persistent startup definitions and worker states. The entry compares
the staged `utc-registration.json` against the active registry, permits only
the four exact container fingerprints and the API Compose fingerprint, and
atomically publishes the preapproved bytes.
A fresh read verifies the published fingerprints, retained identities and actual
Laravel/PostgreSQL sessions. Preserve the original container and authority for
recovery. Do not replay deliveries or repair stored timestamps on rollback.
Missing host enrollment prevents plan creation. A source merge or a previously
issued verification receipt cannot activate this maintenance operation.

### Ordinary feature deployment

Use `oldtest-deploy` for Formal only. Start only with formally merged source
and an explicit OLD Test deployment request such as “OLD Testに反映してください”.
Neither source merge nor successful CI triggers deployment. Keep each
repository's Required Checks, lane-specific review, contracts, Migration
Allocation Lock and squash merge requirements. Never apply migrations to
the shared OLD Test database before merge.

Compare the current protected [adoption record](#host-integration-and-acceptance)
with the reviewed entry, installed registry, policy and enabled targets.
Use the revocable standing policy only within its enrolled scope. Preserve
individual GO for exceptions and [Canonical recovery](#canonical-deployment)
under the same exclusive runtime lock.

Minimize elapsed time from investigation through Technical PASS, including
preparation, retries and recovery. Use the source diff, runtime scope and
previous HOLDs to focus read-only preflight. For example, check executor
support and candidate or envelope validity before Canonical Prepare, or
mount order, dependency readability and unit ownership before a switch.
Preserve approved feature switches, payment settings, ENV, workers and
timers against measured state. Keep all applicable release and Security
gates. Treat OLD Test data as test data without adding Production reviews.

[Reuse CI and verification results](../ci/README.md#validation-and-reuse)
only while their identity, inputs and validity still match. Avoid duplicate
builds and unnecessary manual CI reruns. Resolve related HOLD causes together
within scope, consolidate required approvals and repeat affected checks
before preparing a fresh candidate or envelope. After Technical PASS, hand
browser verification to the Human.

After adoption the operator prepares a plan for a merged change, for example

```text
oldtest-deploy api admin --session OLDTEST-EXAMPLE --prepare --platform-source PR@FULL_SHA --contract sha256:DIGEST
oldtest-deploy api admin --session OLDTEST-EXAMPLE
```

Run these fixed commands through the existing restricted sudo entry as
`oripa-old-deployer`. After one-time policy enrollment, the second command
verifies the same plan under delegated authority. Human server login, manual
GO registration and the fixed one-hour Human approval deadline are unnecessary.
Until enrollment, honor the installed approval requirements.
Root-started Codex uses `runuser -u oripa-old-deployer -- sudo -n /usr/local/bin/oldtest-deploy`
with the ordinary prepare or execute arguments. This enters the enrolled real
UID before the restricted sudo check.

When updating the dedicated Storefront Node, use the protected bindings and
adoption procedure under the common lock after all affected sessions close.
Enroll the versioned binary path, measured version and SHA-256 together.
Retain the previous binary and register its three fields under
`storefront.retained_nodes` keyed by the previous manifest identity when the
serving release uses a different toolchain. Measure the unit template with
`unit_template` from the accepted definition, release directory and binary.
The builder runs pnpm and both Node verifier passes with the enrolled binary.
The sealed manifest binds their observations to the compiled release.

For a serving Canonical release, check its consumed acceptance record, source,
tree, build authority, installed dependencies, compiled digest, file checksums,
unit and actual listener. Enroll its unchanged manifest identity, source PR/SHA,
session, contract, recipe digest and build authority digest in
`storefront.canonical_release`, with the corresponding verified Storefront
asset in the existing protected asset registry. Preserve both the original
unit and its recovery evidence. The ordinary reader uses this registration
for pre-handover listener checks. Build reuse also requires the full compiled
digest to match. Runtime-generated route cache can make a serving Canonical
directory ineligible for reuse. Preserve its sealed artifact for recovery.

Select `api`, `admin`, `storefront`, their combinations, `all`, or
`worker NAME`. Use `--storefront-source PR@FULL_SHA` for Storefront, and
repeat `--migration FILE.php` for each reviewed additive migration in order.
The contract digest identifies the approved published manifest. Validate the
selected application and the retained counterpart against the formal manifest,
client, testkit, API compatibility and actual installed dependencies. Use the
approved alpha.54 release for the existing installation.

The private, immutable plan records targeted repository/PR/SHA, recipes,
contract, previous identities, config fingerprint, Worker states, migration
and recovery scope. The journal records fixed-head checks, review comment,
tree, artifact/run IDs, digests, intent and observed results. The ordinary plan
also binds the administrator policy digest. It covers API, Admin and Storefront,
the corresponding registered running consumers, selected classified additive
migrations, artifact/build acquisition, verification, health and bounded recovery.
ENV/provider changes, permissions or Security enrollment, independent SMS image
replacement, new workers, destructive or unclassified migrations, database resets
and real payment/notification tests require separate Human decisions. Production
uses its own entry and authority. Standalone worker sessions retain individual GO.

For the separately approved Stripe TEST activation, enroll `site.stripe_test_env`
in the protected registry. Bind the accepted application session in `release`,
its plan digest in `release_plan`, the exact exception session names to their
phases in `sessions`, and a pinned site readiness probe in `procedure`.
The probe's `ready(plan, api, guard)` must verify the operator's TEST settings
and original worker states. For `workers` require successful signed TEST webhook
acceptance and unsigned rejection. For `provider` also require actual successful
scheduled runs from both enrolled timers since worker activation and a TEST API
read. A busy skip is insufficient. For `stop-new` retain processing of existing
Stripe payments. Keep private inputs and probe evidence on the OLD Test host.

Run `oldtest-deploy stripe-test-env --prepare --session SESSION` and then the
same selection without `--prepare`. Each phase reuses the admitted API image.
Compose resolves all six settings from its existing protected ENV file. Seed
the two switch lines with `false` and `univapay`. The entry updates just those
two lines under the deployment lock and fresh receipt. Execute `initial` first,
check the webhook, execute `workers`, and enable the two preinstalled timers.
Observe both scheduled results before `provider`. Keep the previous provider's
worker active for at least 24 hours. `stop-new` routes new cards to the previous
provider. Reconcile a partial private start under the common lock before retrying.
Completed sessions return their recorded outcome. Host registration and browser
acceptance remain separate from source merge.

### One temporary Stripe LIVE browser check and TEST restoration

The administrator can enroll exactly the two dated sessions in `old_test_stripe_window.py` for the accepted PR #757 API release. Preserve the root-only four-value TEST backup beside the protected ENV. Compare its contents with the running TEST API before enrollment. The four entries are the Stripe mode, publishable key, secret key and webhook signing secret. Keep all four values inside the protected boundary.

1. After code adoption, register `site.stripe_window` using the existing bindings/adoption procedure. Its fields are `release`, `release_plan`, `account`, `test_values` and `live_values`. Use the fixed accepted release and plan, the expected Stripe account ID and the existing canonical object digest of each four-key dictionary. Values, digests and provider identifiers belong in the private registration. Install the reviewed module and update the existing PHP authority adapter registration. Restrict the sudo selection to the literal operation below, optional prepare flag and the two exact session IDs.
2. In the Dashboard, verify the LIVE key pair belongs to the expected account, the enabled OLD Test HTTPS endpoint, its signing secret, and its seven subscribed events as listed in `EVENTS`. Verify old-mode deliveries have settled and that a responsible operator can track refunds and disputes after restoration. Stripe delivers these event types account-wide. A separate endpoint URL or signing secret on a shared merchant account does not establish site isolation. Hold if another site's events can reach the endpoint, or delivery provenance is unknown.
3. Record that verification in the root-only session's `dashboard.json`. Bind `session`, `account`, `release_plan`, `live_values`, `endpoint`, sorted `events` and the end of the observed window as a Unix timestamp in `valid_until`. Set `dedicated_live_account`, `endpoint_enabled`, `signature_verified`, `keys_match_account`, `dashboard_followup_assigned` and `outgoing_mode_deliveries_drained` only after checking each fact. Keep credential material out of this record. Freeze Dashboard edits and restrict browser access to the designated tester during the window.
4. Execute the LIVE selection below. A completed, closed Session of the opposite mode can remain inside the reconciliation horizon. The Worker may issue a read that fails on the other mode's key. Unsettled payments, attempts, Sessions, receipts, jobs or inconsistent terminal state hold the switch. Immediately before file publication and API recreation the executor uses a PostgreSQL transaction and nonwaiting table locks to keep the checked financial state stable. Writes to the affected tables can wait briefly during the switch. Workers and timers continue running. A busy writer holds the operation before cutover. An interrupted database connection releases its locks. Reuse the same session to resume.
5. After Human browser completion, record the LIVE payment's platform and provider references in the protected operations record. Check settlement, deliveries, worker processing and post-payment follow-up ownership. Enroll the restore session's Dashboard evidence with `browser_finished` and `deliveries_settled` as true. Use the second selection. Verify Laravel configuration, API health, worker references, scheduled runs and the accepted registry. Retire this narrow sudo registration after restoration and retain the session journals and payment history.
6. The Dashboard owner monitors subsequent LIVE refunds, dispute opening and closure for those payment references. Record the event ID, provider object ID, amount, currency, outcome and platform payment reference in the protected record; reconcile discrepancies using the approved financial adjustment process. Deduplicate by provider event ID. The TEST worker uses its TEST key and signing secret after restoration. Keep the Dashboard follow-up independent of that worker.

```sh
oldtest-deploy stripe-window-env --prepare --session STRIPE-WINDOW-LIVE-20261203
oldtest-deploy stripe-window-env --session STRIPE-WINDOW-LIVE-20261203
# After the Human browser check and LIVE delivery reconciliation
oldtest-deploy stripe-window-env --prepare --session STRIPE-WINDOW-TEST-20261203
oldtest-deploy stripe-window-env --session STRIPE-WINDOW-TEST-20261203
```

### Approved API application settings

For an OLD Test API setting the Human specifies the service, names and desired
values. An administrator checks the consumers in the admitted application source,
current effective values, protected Compose ENV file and current API release.
Only enroll ordinary, non-secret application settings. Provider or LIVE switches,
connections, outbound destinations, identity, credentials and security controls
keep their separate procedures. Names alone cannot establish these semantics.
The restricted entry accepts a session identifier. It takes no caller-provided
variables, values, paths, Compose fragments or commands.

Use the existing administrator registration procedure under the shared lock to
add one unique record under `site.api_env.sessions.SESSION` in `bindings.json`.
Preserve other registrations and record the new registry digest in the existing
adoption history. Bind `release` and `release_plan` to the accepted API session
and its plan digest. For example, the `approval` field of that record can be

```json
{
  "service": "api",
  "classification": "ordinary-application-setting",
  "changes": {
    "V2_STRIPE_LINK_ENABLED": {"before": null, "after": "true"}
  }
}
```

Use application names in the `V2_`, `FEATURE_` or `ORIPA_FEATURE_` namespace.
New names require only this private registration. Use JSON strings for simple
scalar values and JSON null for absence. The optional `file_before` and
`file_after` describe a file value that differs from the effective container
value, e.g. a Compose default. The executor checks both. A restore uses a fresh
session with the previous effective and file values from the protected plan.
Restoring absence removes a previously added assignment and its Compose override.
An image or base Compose setting that supplies a different effective value causes
a HOLD before switching. Keep active Compose inputs in their session directories.

Run through the existing restricted entry

```text
oldtest-deploy api-env --prepare --session SESSION
oldtest-deploy api-env --session SESSION
```

The projection checks the whole Compose model and effective image environment.
Prepare and pre-switch verification also render the existing Compose files with
the proposed ENV bytes at their original path in a private mount namespace.
If this changes the exact pre-switch Compose digest, the session stops with
`api_env_write_changes_base_compose` before publishing the protected file.
This includes an unset service passthrough or direct service `env_file` whose
resolved model changes. An unavailable preview also stops the operation.
The switch uses the admitted image and enrolled PHP evidence with a fresh
operation-bound receipt. It edits only the approved ENV assignments, recreates
the API privately, restores egress, reconciles the existing pins, checks API
health and publishes the observed configuration and Compose fingerprints.
The executor verifies worker states and the Stripe timer definitions. Repeat the
same session after interruption. The journal, ENV digests, private network,
successor identity and two registry publications distinguish the completed
effects. Resolve an unknown identity under the existing recovery authority.
The per-change operation requires no repository change, CI, build or migration.

At installation the administrator provisions root-private `ordinary-policy.json`
beside the bindings. Its fields are `kind=ordinary-v1`, positive integer
`revision`, `environment=old-test`, `executor=oripa-old-deployer`, enrolled
`targets`, local machine digest `machine`, and boolean `enabled`. Run the
ordinary command as the registered deployer through the existing fixed NOSETENV
sudo rule. Root-started Codex enters that UID with the runuser command above.
Verify the deployer cannot edit either
configuration, issue a personal GO, or use general sudo, Docker or privileged App
operations. The administrator atomically disables the policy to revoke it.
Increment the revision on each replacement or re-enrollment to invalidate old
plans. Preserve outstanding intents and reconcile the last actual identity, pin,
ledger or build run read-only before authorizing more work.

After 24 hours without verified progress the running session pauses. On an
explicit resume request, call the same fixed entry with the same targets and
session. Recheck policy, current state, retained identities and outstanding
intents. Discover ambiguous outcomes before further effects. Refresh an expired
Security Receipt through its original verifier. Request deadlines, receipt TTLs,
per-command timeouts and retry limits apply independently. Technical PASS closes
the session against repeated effects. Browser verification belongs to the Human.

Reuse formally admitted local images after checking OCI revision, image ID,
architecture, recipe, contract and current target security. Remote expiration
applies to new downloads. On a cache miss, first find an existing matching
formal artifact or in-flight run. Dispatch the existing AMD64 workflow once
for the missing API/Admin selection. The opt-in path requires the adopted
dispatcher identity and approval digest. The default workflow path continues
to require Canonical Authority. Stage Storefront using the established
unprivileged build, real dependency layout, pinned Node and systemd
`next start`. Preserve the current release until staged readiness passes.

Without declared migrations, verify schema compatibility from pinned
inventories without querying the database for migration or receipt checks.
For approved additive migrations, verify the OLD Test database and reconcile
the ordered ledger with the previous Formal inventory and approved additions.
Keep historical files byte-identical and check compatibility with existing
writers. Never give branch PHP the operator connection. For migrations
previously applied before merge, follow the
[Formal evidence rules](../../architecture/V2_RELEASE_GATES_FINAL_REV2_2026-08-30.md#old-test-formal-evidence).
Each verified receipt must have a ledger row and match the exact blob when
the file is present in the target source. HOLD on unexplained differences,
reused numbers, unplanned files, unknown outcomes or destructive operations.

Drain only the declared writers. Take a backup only if declared. Apply only
the pending approved files in order before switching API. Never replay an
applied file, reuse an allocation or roll back shared data to reconcile a
release. Preserve provider and notification fences, existing ENV and financial
invariants. Financial pending IDs, historical totals and quota counts are
outside the ordinary release gate.

When both are selected, establish Admin process readiness before switching
API. Update running API image/pin consumers. Verify active exec-oneshots on
their existing schedule. Leave independent SMS and inactive services alone.
Check the sender lock has been released before resuming LINE. A running
oneshot can temporarily have no next elapse. A successful business rejection
of an expired reservation is a valid job outcome. Internal HTTP 200,
API app/DB/Redis/storage, effective proxy mapping and the existing external
TLS/Basic 401 challenge constitute service health. Browser actions remain
with the Human.

### Host integration and acceptance

For ordinary API releases, verify the monitor against its current container
before switching API. If the accepted replacement removed that exact container,
the monitor may log a read-only check failure while waiting for its pin.
Reconcile the old identity, new OCI revision, immutable plan, API health and
completed API journal result. Verify the enrolled program, empty process group,
current invocation and its precise failure after the new container started.
Under the common lock and a fresh operation-specific Security receipt, repeat
the idle check before replacing the reference. An unknown pin or result holds.
Only a proven pending monitor or F2B reference write can resume a recorded
switch intent. Keep completed service switches and all other intent rules.

Observe scheduled acceptance after releasing the runtime and F2B locks, while
retaining exclusive ownership of the simple deployment transition. Require
a new structured healthy monitor result or its enrolled business warning and
a completed worker and purge invocation using their actual runner. A busy
skip waits for another run. Reacquire the runtime locks and revalidate the
selected services and references before Technical PASS. Short timer contention
on the common lock waits up to 20 seconds. A competing simple transition
reports a separate conflict. Artifact acquisition stays outside this interval.

An administrator may enroll one expressly approved in-flight continuation when
updating the reviewed binding code. Beside the registry retain the original
private bytes as `registry-before-continuation.json`. Set the root-private
`registry-continuation.json` fields `plan`, `previous` and `current` to the
exact plan digest and the two registry byte digests. Verify the installation
under the shared lock and record the updated adoption. The executor compares
both registries and permits only digest changes for the existing scoped module.
Keep every operation, function, site setting, standing policy, plan and journal
intact. The executor still measures fresh Security receipts for remaining work.
Remove the single-plan grant at closure. New plans bind the current registry.

The Canonical Executor consumes an exact execution envelope. The installed PHP
verifier instead takes a policy and a verification request. For each selected
PHP operation the simple entry prepares that request, binding the plan, source,
artifact, image, recipe, logical target and verification request deadline. Enroll
`php-gate-inputs` to supply approved evidence and independently pinned Gate,
template and recipe bytes. Enroll `authorize-php-request` in the private
authority to verify the applicable plan authority and exact effect and issue the policy
grant for the computed request hash. The entry checks that all other template
constraints are identical, then calls native `verify` and `validate_receipt`.
The private journal records the binding and receipt digests. A denied image,
absent grant or changed scope holds. Receipt expiration requires fresh
measurement under the still-valid plan authority. Canonical policy files stay read-only.

Phase 4 enrollment requires the following checks before enabling the entry.

| Binding | Acceptance before enrollment |
| --- | --- |
| GitHub App | Enroll `github-read` with the read-only App installation for each selected repository. The entry permits only the fixed metadata and pinned content endpoints used for source/contract/artifact checks. Enroll the fixed OLD Test workflow, main ref, plan digest and approved inputs. Existing Canonical dispatch accepts only task, PR and SHA. Enable the scoped dispatcher and workflow opt-in together after review. Adopt an in-flight run by identity. The fetcher must stage the private ZIP by artifact ID and verify the GitHub digest, with no caller-selected URL or destination. |
| Admin and independent SMS | Enroll target-specific security measurement. Historical Admin scan/SBOM/native-runtime evidence and SMS exceptions have release-specific authority. Bind fresh measurements to the selected identity and effect. |
| Worker | Observe each actual unit independently. Rebind D4 and both UnivaPay consumers to the new API container ID. Verify the expected API image used by the F2B worker and purge runner separately. Name-based prize exchange and scheduled publication use their next scheduled run. Preserve every inactive unit. Inspect process health independently of business warnings. |
| Storefront | Verify the staged release manifest, build ID, installed pnpm links, contract packages, Node and proxy routing. Bind staged health to the selected directory, listener and service. Prove that the old unit can be started again, including its transient unit definition, before stopping it. |
| Coexistence | Install disabled on OLD Test after separate approval. Exercise the registered private operations with isolated resources, including the App grant and target-specific verifier. Confirm both entries honor the same lock and can read the retained recovery assets. Registration requires no application restart. |

After enrollment normal releases use zero release PRs, release-specific CI runs,
individual GO registrations or manually prepared envelopes. A cache miss needs one
Platform workflow for the selected images and at most one Storefront build.
The entry serializes each session independently while it checks GitHub, obtains
artifacts or waits for a build. It takes the common lock for the local plan
snapshot, a required Docker import, and the runtime transition. After acquiring
the transition lock it rechecks host state and each retained identity before
any switch. Brief contention gets a bounded retry. Resume the same session
to reuse its verified artifacts. Enable cold acquisition only after verifying
the scoped dispatch and adoption of an existing build.
Resume only observed safe steps. To return to Canonical, close or reconcile
outstanding intents and release the shared lock. Use the retained source/image
only after checking schema compatibility. An applied migration needs its own
database recovery decision.

Launch only the reviewed, protected installed code with a clean Python and
command environment. Keep private state, policy and exception GO administrator-owned.
Never grant the deployment user Docker group membership or general sudo.
The private site boundary is deliberately separate from the public repository.
Its fixed operations are defined by `Site.call` in
`scripts/ops/old_test_simple.py`. At adoption install the small source
bundle and the reviewed private procedures in its `private/` directory.
The root-private `/etc/oripa-old-test-simple/bindings.json` contains
`environment` (`old-test`) and an `operations` map. Each entry selects
a local module basename, its `sha256` digest and a named `function`.
The caller cannot supply any of these. Bindings are pinned in the plan.

The reviewed functions in `scripts/ops/old_test_bindings.py` implement the
site operation ABI. At adoption, copy those functions into the protected
private module directory with their reviewed digest. Install the imported
helpers in the trusted source bundle. Enroll the measured site profile under
`site` in the same registry. It binds the machine, available targets, private
network, existing service definitions, approved configuration and contract,
App transports and independent security policies. Keep actual enrollment
values on the host. The deployment user can neither edit the profile nor
write the Human GO. Enable only the targets exercised with that profile.

Prepare the build recipe before taking the common lock. The App reconciles an
exact workflow run before dispatch and records the attempt before sending it.
A previous protected-main workflow can be identified from its exact formal
artifact name and embedded authority. A lost dispatch reply never authorizes
another build. Storefront prepares its dependencies in isolation. Its former
transient definition and release must remain available for recovery.
Each enrolled function takes a copy of the scoped plan, the logical target,
operation data and a session-check callback. Only read-only proposal receives
an empty callback. Check the session immediately before every private effect,
bound each subprocess timeout and return sanitized data.
Use actual private measurements for the Security and environment gates.
Phase 2 includes the coordinator, artifact admission, selected
Compose/systemd switch, migration command and HTTP probes. Existing private
Canonical executors consume exact envelopes and cannot be substituted for
this interface. A missing binding holds before a switch.

| Site operation | Required observation or effect |
| --- | --- |
| propose, preflight | Measure OLD Test host identity, selected runtime/config/ENV, private networks and mounts, TEST provider/notification fences, effective proxy, capacity, inodes, compatibility and Canonical entry inactivity. Read only the relevant worker inventory. Bind old state and approved recipes. |
| find-asset, verify-retained, cache-admission | Return a protected previous admission, a formally downloaded archive ID, or a cache miss. Accept cache writes only from the trusted entry after inner/outer verification and local OCI inspection. Verify Storefront vendored packages, actual dependencies and build identity. |
| ensure-formal-build, prepare-build | Use only the approved fixed GitHub dispatcher/download operations or the existing Storefront builder. Adopt the same run on resume. Distinguish an expired remote artifact, a verified local image and an unknown dispatch. |
| security, switch-binding, database-binding | Measure the selected image/build and configuration under the bound authority and current verification deadline. Check mount/network/ENV and staged units immediately before effects. Verify database identity, additive classification, next ledger file and required writer drain. |
| observe, migration-inventory | Reconcile actual before/after identity, ordered ledger and effects. Return done only on positive evidence. Partial, conflicting or ambiguous state holds. Read-only ledger commands that need Artisan JSON use `SHELL_VERBOSITY=0`. |
| drain, resume, switch for registered workers, exec-binding, worker-states, worker-lock-released | Permit fixed registered actions only on their approved existing runtime. Revalidate running/held state. For a pin bind the actual new API container/image. Limit sender lock ownership to the drain and release before resume. |
| health | Prove effective local proxy routing/listener ownership for the selected role, or query the registered worker/timer process, last result and next trigger. Provide only the sanitized metadata required by the entry. |

For ordinary API enrollment, pin the approved private timer reader under
`site.ordinary_timers.reader` and the two enrolled static digests under
`pins` keyed by `prize-exchange` and `scheduled-publish`. Verify executable,
argv, container, lock, unit files and drop-ins. Exclude PID and last-run
timestamps. Reuse the invocation-specific UnivaPay business warning check,
including exit status, journal evidence, empty process group and recheck under
the lock. Preserve Paidy OFF and all pre-deployment worker states. Preserve
the accepted UTC database session and Tokyo application/PHP fingerprints in
both launch definitions and the active registry.

At handoff retain the historical Phase 4 adoption record and UTC maintenance
Technical PASS. After authorized installation append the current entry source,
policy revision/digest, registry digest, enabled targets, and acceptance status
to the private adoption record. Re-read the registered bytes. Each new operator
compares this current record with the installed state. UTC maintenance evidence
covers its four roles only. Record elapsed time from request to Technical PASS,
build/CI reuse, errors, HOLD count, Human waits/approvals and browser handoff
separately. Keep identifiers and site-specific measurements in the private journal.

Before adoption exercise these bindings offline against the actual private
interfaces, including source review format, GitHub App permissions, migration
ledger, retained units, Gate measurements and the common lock. Keep the
simple workflow switch disabled until this passes and Human approves installation.
No host procedure may accept caller-provided paths, ENV, shell or units.

After an interrupted effect, resume the same session. Adopt a measured
successful effect. Hold an ambiguous switch, build dispatch, migration or
financial effect for reconciliation. Preserve successful target results and
verified builds. For fallback, finish or reconcile the in-flight operation,
disable the new entry and use Canonical under the same lock with its existing
GO. Reusing the previous app image requires verified schema compatibility.
Database restore, reverse migration and out-of-scope ENV changes need a
separate Human decision.

Keep current and necessary previous images/releases, stopped-worker inputs,
all in-flight development/Production Authority assets and referenced evidence.
After success retire unreferenced completed worktrees, duplicate ZIP/tar
files, temporary verification copies and task-local Trivy DB copies. Retain
only needed backup generations and the small source/digest/journal/handoff
records. Review storage at 80% usage. Cleanup failure is a maintenance item
after technical PASS. The Docker volume deletion prohibition stays in force.

## Canonical deployment

Status: Source implementation / deferred Runtime acceptance. This runbook does
not authorize execution. Source review/merge and one exact-candidate OLD Test
Runtime GO are separate. No Production, feature activation, grants, provider
requests, ENV, S3, Nginx, or CI configuration changes belong to this command.

## Node 22.24.0 Admin preparation

For the next approved Admin-only candidate, bind the exact 22.23.5 to 22.24.0
NODE_VERSION transition and its old/new image identities. Use the established
Admin-only procedure below, with the base digest from the reviewed Dockerfile.
Preserve the previous image for rollback. Agency needs independent source approval.

For ordinary `oldtest-deploy`, adopt the merged Admin measurement, host adapter,
bindings and simple entry through the protected installation procedure above.
Include the canonical ENV check from #775. Re-read the installed module and
procedure hashes and record the new registry digest before preparing the plan.
Under the shared lock, retain the previous Admin image, admission, configuration
fingerprint and registration. Set `site.admin_gate.node` to `v22.24.0`, retain
the enrolled Next version and add `site.admin_gate.node_22_24_transition` with
`previous_image` (the serving Docker image ID) and `source` (the exact merged
application SHA selected for the Admin artifact). Keep the old container
configuration fingerprint throughout this transition.

Prepare an Admin-only session without migrations. Cold acquisition obtains the
successor ID from its source-bound AMD64 admission. Both Dockerfile stages must
use the exact versioned Alpine tag and digest in the verifier. The existing
scan, SBOM, isolated Node/Next/Sharp and health probes precede the switch.
The canonical check compares all effective ENV keys across the image pair.
Observe the successor and complete the session before re-enrolling its measured
configuration as the ordinary baseline and retiring the transition registration.
For separately authorized recovery, restore the transition registration and old
configuration fingerprint, select `v22.23.5` and use the retained, verified
old source and image in a new Admin-only plan with fresh evidence. Apply the
Composer security release to API in its own session.

## Node 22.23.5: Admin-only preparation

The protected OLD Test Workflow, Source Authority validator, archive verifier
and candidate helper support `image_mode=admin-only`, `platform=linux/amd64`.
This mode is valid only for OLD Test. It builds/packages exactly Admin, skips
the API recipe and API Build, rejects extra images, and retains protected-main,
merged Source/Tree, Required Checks and `activation_authorized=false` validation.
It does not change the current approved-source manifest or Production Authority.

Both Admin Docker stages use the multi-platform Node22.23.5 Alpine index
`sha256:1314fb30ec37592d5845e5a160d522c0e680972aa534549940b8d73bde88481a`.
Registry metadata resolves linux/amd64 and linux/arm64 to Node22.23.5 and
Alpine3.24.4. The new Alpine image must still pass the existing image security
scan and isolated startup/health/native-module checks after formal Build;
metadata resolution is not runtime acceptance. No pnpm/Next/React/Lock update
is part of this change. Published alpha.52 package engine pins remain historical.

Use `--services admin` and no migrations. The helper stops/switches only Admin;
it does not fence API writers, touch timers, rebind F2-B/UnivaPay or change
Storefront. Preserve all nonselected services in the outer Canonical exact
envelope and validate their unchanged identity before and after each effect.

The only permitted image ENV difference for this Node maintenance is an explicit
candidate member (included in its identity, never added after approval):

```json
{"image_environment_changes":{"admin":{"NODE_VERSION":{"before":"22.22.3","after":"22.23.5"}}}}
```

It requires Admin-only/no migration and exact old/new image IDs. All other ENV
keys must remain identical. The inverse mapping applies only to the preserved
old image during independently authorized recovery. No blanket ENV exception.

The installed host Executor remains a separate hash-pinned security boundary.
Source merge alone does not install or enable it. During formal preparation,
bind its Admin-only selection to the reviewed candidate helper, exact new
Source/Control/Artifact, deployment lock, fresh Security/Artifact observations,
TTL300 receipt and old-image recovery. The existing PHP Gate cannot be claimed
as Node security verification. Reuse the existing image scan for Admin and
require its real successful evidence; no empty Gate set, invented receipt or
direct helper `apply` is an alternative to the installed Executor. If the
installed exact-envelope path cannot authorize this selection, HOLD before
any stop and complete its bounded reviewed binding first. Do not use normal
mode to work around that boundary by rebuilding or restarting API.

After Merge GO: bind the actual Squash SHA in one OLD Test Authority update,
Build Admin once, verify image architecture/OCI Source/Node22.23.5/Alpine3.24.4,
image scan and Next health, then prepare the exact envelope with all retained
services and rollback identity. Runtime remains subject to separate Exact GO.

Agency is a separate follow-up: retain its current immutable Source, package
and Lock hashes and image in private evidence; build from that exact application
tree with only its two Node base lines (and any actually needed engine assertion)
changed. Do not build Agency from current main, which changes its Next/UI/Lock.
Old Frontend and shared-host Preview Node processes remain unpatched by this
Admin/Storefront task. Current NEW Production and its pinned Artifacts are
unchanged; future common Source Builds use the new base after separate approval.

## Prepare once

Use the existing Human-managed root execution path. Keep source checkouts and
dependencies prepared outside this command. Reuse the reviewed Source Authority,
approved merged Platform payload, compatible exact Storefront SHA/client/testkit,
and canonical OLD Test Artifact described in [preview-image-build.md](preview-image-build.md).
Do not dispatch another build for an already usable Artifact.

`prepare` creates only one root-private candidate JSON in an existing root-owned
0700 directory outside the repositories. It does not download, extract, build,
load, stop services, back up, migrate, or install dependencies. Supply an existing
root-private Artifact directory previously obtained through the formal
`download-old-test-artifact` wrapper. If it is absent, expired, or rejected, HOLD;
obtaining an Artifact is a separate existing preparation operation, not an
implicit permission to write files from `prepare`.

```bash
python3 scripts/ops/old_test_deploy.py prepare \
  --task-id <DEPLOY_TASK> --candidate <PRIVATE_DIR>/candidate.json \
  --artifact-directory <FORMALLY_DOWNLOADED_DIRECTORY> \
  --artifact-id <ID> --artifact-digest sha256:<DIGEST> \
  --platform-source <EXACT_APPROVED_PAYLOAD_CHECKOUT> \
  --current-platform-source <EXACT_CURRENT_DB_BASELINE_CHECKOUT> \
  --services api admin
```

For Storefront add `storefront` to services and supply `--storefront-source`,
`--storefront-sha`, and `--storefront-unit`. A Storefront-only candidate uses
`--services storefront` with only those three Storefront inputs, Task and candidate
path: omit all Platform source and Artifact options. No Platform Artifact lookup,
expiration check, download or image load occurs; API/Admin, SMS and F2-B are untouched.

Only two exact existing tracked Runtime differences are accepted: the single
`allowedDevOrigins: ["test.luxe-pack.biz"]` addition and the `next dev` generated
`.next/dev/types` references in `next-env.d.ts`. Their hashes are bound to the
candidate. Prepare the same reviewed overlay in the new checkout beforehand;
the deployment script never edits or cleans either source checkout. Other
tracked differences, untracked source or missing dependencies cause HOLD. The
unchanged vendored-contract verifier runs from the selected checkout during
apply before service stop; its temporary extraction is outside prepare.

The candidate fixes Task, source PR/SHA, Source/Control/Recipe Authority, Artifact
ID/digest/provenance/file fingerprints, selected services, ordered migrations,
old image/container identities and Compose configuration fingerprint, and
applicable Worker/Timer/Storefront rollback state. Secrets are never serialized.
Current-main authority drift and expiration remain governed by the existing
Wrapper. There is no offline exception or Artifact retention extension.

Prepare relies on the private formal download record and read-only fingerprints;
the canonical full archive verifier runs again during `apply`, before stopping
anything. Its temporary decompression is deliberately outside `prepare`.

## One Runtime GO and apply

Review the candidate and returned `candidate_identity`. The single Human GO must
identify that SHA256, services, ordered migration files, existing Worker/Timer
pause/resume and F2-B Image pin update, and the bounded rollback below. Passing
`--go` records that separately granted authority; knowing a hash alone is not
Human approval. A Source Merge, old report, or dry-run is never Runtime GO.

```bash
python3 scripts/ops/old_test_deploy.py apply \
  --candidate <PRIVATE_DIR>/candidate.json --go <APPROVED_CANDIDATE_IDENTITY>
```

All three commands accept `--dry-run`. Dry-run performs read-only preflight only;
it never loads an image, writes a candidate or override, stops/starts a service,
backs up, migrates, or runs HTTP readiness probes that could compile `next dev`.

Apply revalidates the candidate, current authority/Artifact and current Runtime
before changes. It uses the exact control-bound canonical verifier and its
host/decompression/OCI helpers, loading only selected missing images. It checks
candidate image environment continuity before stopping anything. No rebuild,
pull, republish, or new artifact format is introduced.

API changes pause both existing F2-B timers, wait for worker/purge completion,
then hold their existing common lock. The script stops only changed services;
Migration additionally stops Admin and the existing SMS service. It preserves
the independent SMS image. Admin starts first; API starts private-only, passes
internal readiness, then rejoins its existing egress network and passes full
Docker and HTTP health. The generic Preview
egress helper is not used for API8621. Original Compose chain, environment,
ports, mounts, private addressing and networks remain authoritative.

Every private-network health poll verifies the selected immutable image ID and
the recorded private network set before API egress is connected. A healthy
container with another image, an unexpected network, or prematurely attached
egress causes HOLD. The same check applies when switching to the approved old
image during rollback. Network IDs and running state are also checked before
and after each HTTP probe; post-connect image/network checks remain in place.

Private readiness calls the existing `/api/health` inside the selected API
container. It requires exactly the known structured response, a timezone-bearing
timestamp, and `app`, `db`, and `redis` equal to `ok`. HTTP 200 requires Storage
`ok`. HTTP 503 is accepted only at this private stage when the preserved
`FILESYSTEM_DISK=s3` configuration reports Storage `error` and all internal
checks are `ok`. This is internal readiness, not complete health. Unknown fields,
duplicate keys, malformed responses, unexpected status codes or internal
dependency failures HOLD. Only connection-refused startup responses are retried;
other transport failures HOLD. The bounded 30-second probe covers the existing
20-second Storage timeout; no Storage setting, ENV or API is modified.

After egress, the same structured response must be HTTP 200 with all four checks
`ok`, and Docker must report `healthy`. Storage failure never counts as release
success. Existing final API/session/Admin acceptance remains mandatory. Rollback
uses the same two-stage readiness and image/network identity checks.

Storefront stops its existing systemd unit and starts the prepared exact source
on the same loopback port 3241 using `next dev`. There is no parallel process,
new port, production build, Nginx edit or reload. The recorded old definition can
be recreated under its recorded old unit name even if systemd unloads its transient
unit. Rollback reuses an available old unit only after checking its recorded user,
working directory, command, public environment, restart/kill policy and stop timeout;
an inactive matching unit is started, not recreated. Conflicting unit definitions
HOLD before stopping the new Storefront. New deployment unit-name collisions HOLD
during preflight. Neither source overlay is deleted or rewritten.

F2-B's existing runner keeps all logic, schedules and lock behavior; only the
exact `IMAGE` constant follows the verified API image. Only previously active
SMS/timers are resumed. Minimal acceptance checks selected OLD Test HTTP
surfaces and Docker API readiness. No authenticated action or business/provider
smoke is performed. Human browser acceptance remains separate.

Storefront HTTPS health allows up to 12 retries at five-second intervals within
a 90-second retry window so `next dev` can become ready after a transient 502.
Each transfer retains its 120-second limit and the command retains its 300-second
outer timeout; the retry window does not interrupt an in-flight transfer.
HTTP 200 remains mandatory. API/Admin retry settings are unchanged; no
`--retry-all-errors`, authentication exception or health skip is used.

## Migration and recovery

With no `--migration`, there is no backup, migration, DB writer-wide stop, or DB
smoke. For API/Admin, PHP migration inventory must still match the declared baseline;
README.md and other non-PHP documentation are not migrations. Historical PHP bytes
and the exact approved additions remain checked. Storefront-only needs no Platform baseline.

For an approved migration candidate, repeat `--migration <EXACT_FILENAME>` in
approved order and select API. Admin is fenced as a DB writer and restarted with
its old image unless an Admin image update was explicitly selected. API-only
Artifacts do not require rebuilding or replacing Admin. The candidate source must contain exactly
baseline migrations plus those files, with unchanged historical bytes. Existence
of 000088 or later is never approval. Incompatible or partially approved source
inventories HOLD; this command does not synthesize a reduced Guard inventory.

The adapter calls unchanged canonical `validate_values`,
`assert_database_target`, `schema_inventory`, and `validate_schema_inventory`
functions with the existing OLD Test Compose/secret-continuity inputs. The
generic `persistent`/`smoke` commands are not deployment commands and are never
called. Canonical full-set/schema rejection remains HOLD, not a bypass.

After writer fencing and pre-Guard, backup uses the established file-backed
`pg_dump --format=custom --no-owner --no-privileges --file` inside the DB container,
full `pg_restore --file=/dev/null` archive parse, then copies to private storage
and records SHA256. It never streams the dump through captured stdout. Full
archive parsing is not a restore rehearsal. Keep the container-side private dump
and protected local backup until the existing retention procedure disposes of
them. Apply each approved file through the verified API image's existing one-shot
Compose path, then run the canonical target Guard. No migration number is
allocated by this command.

```bash
python3 scripts/ops/old_test_deploy.py rollback \
  --candidate <PRIVATE_DIR>/candidate.json --go <APPROVED_CANDIDATE_IDENTITY>
```

Before service stop, failure leaves the existing app in place; after timer
fencing, rollback restores only the previously active timers. After switching,
rollback restores retained old image IDs, Storefront source/start definition and
matching F2-B pin. Old images and source directories are never deleted.

After any attempted Migration, rollback requires a completely verified target
schema and previously reviewed old-app compatibility recorded during prepare
with `--rollback-schema-compatible`. Migration 000097/000098 candidates cannot
opt into old-writer rollback with that flag: after an attempt they require
forward-only recovery review. Partial/uncertain migration or unknown
compatibility HOLD with services stopped for investigation. Schema stays forward;
there is no automatic DB restore or down migration. Backup/Guard/switch/health
failure never unconditionally resumes workers in a `finally` block.

Candidate progress is retained in the same JSON. Do not re-run `apply` on an
attempted candidate or edit progress to bypass a failure. Review its phase and
use bounded rollback or an independently reviewed forward recovery.

## Offline verification

```bash
python3 -m unittest tests.ops.test_old_test_deploy
python3 -m unittest tests.ops.test_old_test_source_authority tests.ops.test_preview_image_pipeline
```

These tests do not connect to Runtime. The Git regression reads real immutable
payload `b5c28015ef94cb80f6702a61b1237cacd91d9863` (87 PHP migrations plus README)
and base `77723309fdd9f27039f7b5cbe804fa3e2a50fbc1` (92 plus README); both Git
objects must be available. It materializes only temporary test-owned files and
references the existing object store read-only; no checkout or index is changed.
Live systemd, network, Artifact import,
backup/migration and browser acceptance require a future separate Runtime GO.

## OLDDEPLOY-205 Source and installed Executor boundary

The repository helper already selects API/Admin from the canonical OLD Test
AMD64 Artifact. Its wrapper revalidates GitHub Artifact identity/expiry and
Source Authority; the control-bound verifier checks archives, OCI revision and
image ID before service stop. It never promotes a locally patched emergency
image to canonical Artifact authority. Loading a selected image uses the
verified archive only, and Compose retains `--no-build --no-deps --pull never`.

Source review on 2026-10-23 also found a separate, host-local execution layer:
`oripa-old-safe-deploy/executor.py`, its `p2-adapter-implementation/adapter.py`,
and `local-gate-implementation/gate.py`. These are not tracked by this repository.
The installed Executor requires `local_exception` / Option B API authority and
chooses that API image instead of the candidate's canonical API image. Its API
switch connects egress before waiting for health. Neither behavior is changed
by this Source PR. Do not invoke the repository helper directly to bypass this
installed security layer or replace installed bytes from this Draft.

The actual receipt issuer is host-local `Gate.verify`; the validator is
`Gate.validate_receipt`, called by Executor `Session.check` and the adapter.
After measurements and input revalidation, issuance sets `observed_at` to the
current clock and `expires_at` to the earlier of `observed_at + 300` and request
expiry. Validation requires `observed_at <= now < expires_at` and a positive
lifetime no longer than the policy TTL. Exactly 300 seconds is expired, not a
grace period. Acquisition, archive verification, migration and health time do
not restart this clock.

Receipts bind policy/request/candidate/Gate hashes, candidate identity,
selection identity (including Source/Image), operation and authority mode.
The request also binds Artifact ID/digest/authority/files, Control and recipe.
Existing receipts are validated rather than renewed by `Session.check`.
Historical acceptance evidence records `receipt_expired` after HTTP acceptance;
this is an elapsed-time HOLD, not permission to extend TTL or reuse the receipt.

The OLDDEPLOY-205 private offline harness loads the exact installed Gate bytes
read-only, mocks inputs/probes/clock, and blocks subprocess execution. It covers
299.999/300/300.001 seconds, future issuance, acquisition delay, changed binding,
wrong Source/Image, request expiry, and new verification versus expired receipt
reuse. This is method-level evidence only: it does not verify real policy inputs,
issue an operational receipt, approve Runtime, or prove a refresh integration.
It is deliberately not a host-dependent GitHub test or a copied/new Gate.

The subsequent integrated-fix GO authorizes a root-private proposal for the
existing host-local Executor/Adapter, kept outside this public Source PR. It
selects canonical API/Admin images, reuses verified archive loading before Gate
measurement, keeps an immutable candidate and separate progress journal, drains
F2-B before taking its existing lock, and avoids Backup without migrations.
Receipt checks surround operations and each readiness poll, service/network
switch, worker resume and completion. Only an honestly expired, originally
bounded receipt can trigger fresh verification by the unchanged Gate; binding,
request or authority failures remain HOLD. A fresh result is validated again
across all required roles. Irreversible operations are never automatically retried;
the journal distinguishes successful commands from unknown outcomes.

Direct Adapter deployment dispatch is held because P2 progress mutation would
invalidate the original Gate request's candidate binding. Canonical deployment
uses the existing Executor's exact envelope; independent worker review remains
verification-only. This proposal is not installed or enabled by Source changes.
Its exact byte hashes, differences and isolated regression results belong to the
separate private handoff. No host code, receipt or private evidence is committed.

Before a future OLD Test release, separately authorize Source Merge and the
reviewed host proposal's installation, then prepare final Source/Control/Artifact
authority and a fresh exact candidate. Preserve the existing Gate and 300-second TTL;
an expired receipt requires fresh measurement/revalidation through that Gate,
with unchanged Source/Image/Artifact bindings and applicable locks. Do not add
automatic exception renewal or retry a consumed candidate. Review the exact
patched current images as rollback assets; canonical provenance alone does not
permit returning to vulnerable PHP. Bind final approved Source/Control through
the separately reviewed manifests, then obtain the formal Artifact and exact
candidate Runtime GO. Source merge, installation, Artifact dispatch, operational
DB work and member-rank Activation remain separate, unperformed operations.

### OLD Test image evidence and writer admission

Run the existing prepare and execute commands for the same session. The executor acquires
and admits the selected artifacts and invokes the registered `prepare-evidence` adapter
for **both** API and Admin before taking the switch lock. Retire the earlier external
maintenance wrapper when adopting this order. Inside the lock it rereads the live images,
ledger, site policy and financial state. Each effect still requires its scoped, expiring
receipt. Ordinary online changes keep the current public listeners available.

The registered scanner stores the original report privately, including a report that
blocks deployment. The scan identity includes the image, source, recipe, pinned scanner,
arguments and local DB generation. Check the report hash and embedded image identity at
each use. A policy can reevaluate the severities collected in that report. Broader coverage
requires a new collection. SBOM inventory uses the image and generator identity independently
of DB generation. Evaluate current vulnerability findings from the scan report. Reuse a
matching admitted artifact member after verifying its receipt, checksum and expanded size.
A technical failure has its own reason and cannot create a passing decision.

The scanner uses its existing dedicated cache, the DB metadata's next update time, and
the identity and change timestamps of its protected DB file. Update once when due, under
the cache lock. A missing update, invalid DB, stale result or ambiguous report stops the
operation. Session timings record the wall endpoints and elapsed time of actual operations
and the inputs to cache decisions. A cache miss under the runtime lock stops the effect.
The next invocation prepares fresh evidence outside that lock. On recovery from a partial
migration, keep the existing closure while restoring evidence for the same admitted images.

#### Enrolling the existing OLD proxy

* In the protected `site.database.writer_fence` binding register the permit directory,
  effective nginx file/hash pairs under `configuration`, OLD TLS `canary_hosts`, the
  API container's listening `api_port`, and the private `forward_sockets`. Bind the
  paths and Git object IDs of routes and handlers for independently reachable writers
  in `unfenced_writer_inputs`. Review other vhosts sharing an upstream, including
  provider returns. Enrollment requires evidence that they can continue safely during
  the selected change. Leave their routing and credentials under their existing owners.
* Classify whether a reviewed migration needs closed ingress using `ingress` set to
  `fence` or `online` on its existing approved blob entry. The existing literal
  create-table classifier can proceed online. `switch_sources` may list a reviewed API
  source needing closed ingress even without migration. The default financial reader
  requires Stripe TEST and uses the Stripe window settlement checks on the verified OLD
  database, including Session classification, pending attempts and undelivered Stripe work.
  Settled LIVE history can remain: a paid Session must match its payment intent and paid-point
  grant, and an unsuccessful Session must be expired and unpaid with no grant. A different approved scope can pin its own
  read-only `financial_reader` in the same binding.
* Install the example response upstreams in the OLD nginx configuration. In every enrolled
  public writer location, retain its TLS, Basic, method, source allowlist, headers and
  URI mapping. Set `$oldtest_ingress_backend` to that route's **private forwarding
  upstream**, include the guard, buffer the request body and proxy to the selected peer.
  Install a forwarding server for each original destination, based on
  `old-test-ingress-forward.conf.example`. Each one repeats the permit check immediately
  before forwarding. This covers a slow upload whose headers arrived before closure.
  Keep the forward socket directory root-owned with traversal limited to the nginx
  service group. Pin the actual inner and outer routes together. Include the OLD
  Storefront, public payment and webhook routes, and the OLD Admin API writer paths.
* Add an exact loopback-only `/_oldtest/ingress-state` canary on each enrolled OLD TLS
  vhost. Set the normal peer to `oldtest_ingress_open`, include the same guard and proxy
  to the selected peer. Keep direct internal health separate. An unauthenticated protected
  request still receives its Basic challenge. An admitted request during closure receives
  503 and Retry-After. Delivery is left to the provider's existing retry and idempotency
  controls. Do not synthesize a successful webhook response.
* Create two root-owned regular files, mode 0600, `human-open` and `deploy-open`.
  Permit directory traversal by the proxy worker and verify SELinux access with the
  actual service identity. Keep administrative maintenance and nginx registration changes
  under the common lock. Manual closure withdraws `human-open`. Only the administrator
  restores that file. Rebind the existing route health reader, proxy configuration hashes,
  gate and adoption records through their existing protected registrations. Verify the
  effective routes, URI/query/header preservation, direct listener ownership, Basic,
  provider retry and all independent destinations before enabling the binding.

The executor journals the original permit inode, atomically renames its own permit, waits
for forwarded requests to drain and checks financial state again. The marker is outside
the API container and lasts across process and host restarts. An existing Laravel maintenance
state prevents replacement. A separately withdrawn human permit always keeps ingress closed.
Resume with the same immutable plan. A failure before a live intent may restore the owned
permit after rechecking the original runtime and ledger. Ambiguous or partially applied effects
keep the fence in place for reconciliation. Release follows immediate health and worker
acceptance. The passive wait for later scheduled results runs with public admission restored.

### OLD Test Storefront build preparation

Use the existing `storefront.dependency_store` registration for a complete offline pnpm store.
When it lacks a locked package, an administrator can prepare a separate seed from the existing
store and retained package material. Match the tarball to its lockfile integrity and verify
the package index and file contents before promoting the seed. Exercise the frozen offline
install in isolation. Register the completed seed through the protected site binding. Each
session takes its own writable copy, verifies the vendored contract and runs the pinned
package manager with `--offline --frozen-lockfile`. Verify that the seed supports the build
host's OS and architecture. A missing package stops preparation before publication.
Installed dependency trees may contain absolute paths into their original session. Fresh
builds start from the selected Git source and public build settings. Cross-release reuse
of `.next/cache` would need its own integrity coverage in the sealed manifest.

The protected build progress records the sealed manifest identity before publishing the release.
If registration is interrupted after the directory rename, resume the same plan. The executor
checks the published layout, compiled hash and admission fields before completing registration.
An unknown build outcome or an unbound release still requires reconciliation. Per-session timings
cover the source archive, contract, dependency store copy, install, build, GTM observation,
release archive and extraction, compiled hash and registration. Registration includes its
final compiled-hash check.

The offline `pnpm build` unit has a 30-minute runtime limit. Its caller allows
another 30 seconds for termination. Other Storefront sandbox steps retain their
10-minute limit. If the unit times out with only the build-start checkpoint,
preserve the journal and verify the unit and its children exited, the release
and admission record are absent, and the prior release still serves traffic.
Use a newly approved plan with its own session for a confirmed failed build.

## First enrollment of a published contract

Continue to use the ordinary prepare command and its pinned manifest for every
registered contract. Only a first enrollment runs the administrator command
below, before preparing a deployment plan. Use the installed, reviewed code,
the existing OLD Test administrator environment and a local Docker socket.

```sh
/usr/bin/python3 -I -S -B /usr/local/lib/oripa-old-test-simple/scripts/ops/old_test_contract_enrollment.py \
  --platform-source "$platform_sha" --storefront-source "$storefront_sha" \
  --ledger-source "$reconciliation_sha" --contract "sha256:$manifest_sha256" \
  --order platform-first
```

Supply full squash SHAs from the registered repositories. For a Storefront-only
change supply the running Platform SHA and `storefront-first`. For a Platform-only
change omit the Storefront argument. For a coordinated release specify the actual
order. Keep the local protected-main tracking refs current through the existing
source acquisition route. Use the reconciled ledger commit for the desired
publication. The reviewed publisher's retained release directory supplies its
merge, run, artifact metadata, exact-ID readback and verified bundle. If missing,
use the existing formal retrieval/readback procedure before enrollment. The
command consumes those files locally. Source identity, vendored package/lock
pins, package digests, published Public API and the intermediate serving pair
must pass. A difference outside the supported compatibility checks requires
review. The operation appends only the requested digest to the site selection.

Keep this command in the administrator boundary. The normal deployment identity
keeps its existing entry points. The command holds the existing session and
deployment locks. Resolve an unfinished current-registry plan through its own
closeout/recovery path first. The protected before-copy and intent are durable
before withdrawal of the executor's required bindings file. The ledger and
adoption are read back before publishing bindings last. After interruption,
repeat the identical command. It checks the actual bytes, restores any partial
registration, then rechecks eligibility. Conflicting changes require manual
reconciliation against the private before-copy. Create the new plan after
registration succeeds. Existing sessions retain their original plan hash.

For the failed build-only PR 296 session, the administrator may run the same
installed enrollment command with the single argument `--retire-failed-sf296`
before enrollment. It checks the original failure, stopped transient unit and
empty process group, identical successor plan inputs, accepted journal and
serving release. It records retirement beside the original journal. Retired
sessions reject both preparation and execution. Other incomplete sessions
continue to block enrollment.

## Conditional API recipe and Debian pin checks

When the selected application's backend Dockerfile changes, compare its exact
Git bytes and SHA-256 with the protected PHP stage recipe before scheduling a
build. Compare the running release separately. The API from #762 used
`9b6189a7070c20d8063daadb7f965ce0c058109b508765d1bc4a7eae2c9351a8`.
The Dockerfile from #768 has SHA-256
`62206310da65b6172486711cd0c16beceb406b8f698e6ab2a7b0f172f821a400`.
For a mismatch, review the exact diff, stages, base identities, architecture
and effective package pins. Use the existing protected recipe registration at
the approved transition, retaining the previous mapping, Image, security
material and rollback registration. Verify that the current API and api-env
still have a matching mapping before any independent use. Preserve the PHP
Gate, Policy, and operation receipts. An unrelated merge alone needs no check.

Keep exact Debian package versions. On a pin update or a retrieval error, reuse
the #768 procedure: authenticate Bookworm InRelease with the archive keyring,
verify Packages index sizes and digests, locate the exact version for both
amd64 and arm64, then verify actual downloads against the index sizes and
SHA-256 values. Review the security changelog and compare both Dockerfile
stages with the policy constant and regression tests. A package still present
in a pool can already be absent from the signed installable index. These
checks shorten diagnosis and do not prevent withdrawal. Run them only when
needed. Existing migration classification, writer selection and ordered
ledger reconciliation continue to govern ordinary migrations.

### OLD Test game transition (GAMEDEPLOY-20261222)

Use only after review, squash and explicit runtime GO. Install the reviewed
control modules together under the existing administrator locks and verify
their hashes. Preserve the prior registry, code, images and release. Use the
ordinary combined plan with Platform #810 and Storefront #344, the enrolled
alpha.64 contract and all three filenames in `old_test_game.MIGRATIONS` in
order. Keep backup disabled for this approved OLD Test operation.

Before Prepare, register each blob in `database.reviewed_additions` with
`old_test_game.registration(name, blob, SOURCE)`. In the writer fence inputs
register ROUTES for the route file and the single COMPOSER blob for both
generations. Verify both sets of 66 Git objects. Ten game endpoints are
added. The existing payment and webhook handlers and shared middleware
stay pinned. Keep both game timers stopped. Check the predecessor, all 125
files, PostgreSQL 17 catalog, target, privileges and ledger before proceeding.

* 126 extends catalog type and draw constraints and guards, adds prize
  metadata and game configuration. Existing types remain valid.
* 127 fills stopped build timestamps, state and exposure from effective
  releases, and introduces rounds and recovery records.
* 128 extends catalog prize references, installs tracking triggers and
  seeds daily returns from rounds excluding fixed wins. Compare the rollup
  with its source before reopening.
* Close ingress and drain prize exchange, scheduled publish and UnivaPay
  receipts. Hold the lock across migration and acceptance. After interruption
  accept only the exact committed prefix with matching intent, schema and
  ledger. If uncertain, retain the fence and reconcile. Never repeat an
  ambiguous migration. The old API cannot serve game records. Preserve the
  predecessor for pre-effect recovery only. After DDL, repair forward with
  writers stopped until the accepted combination is healthy.

Use the existing protected single-key file. Never generate a replacement or
pass it to ordinary api-env. Register `old_test_game_runtime.registration(api)`
under `containers.api.game_mount` for the verified old API. Only the API
receives the read-only file. The isolated candidate and live Laravel probes
require effective equality, probes disabled and test payment classification.
Record only success or failure. Refuse missing or conflicting inputs. Bind
all registry changes to adoption records using the normal administrator
procedure. After Technical PASS confirm the new live configuration and
Compose fingerprints, promote both from game_mount, remove that transition
and pin the new route blob. Retain the mount through later switches.

Check for duplicate schedules. After acceptance and ledger 128, register
`site.game_timers` as `["publish", "purge"]` under the same locks. Install
the three files from `infrastructure/old-test` as root-owned units, reload
systemd and enable and start only the two new timers. Keep the eight existing
timers. Publish runs every minute and purge runs hourly. Do not enable the
whole scheduler. Each oneshot resolves the accepted API from Compose, plan,
journal and admitted image, then checks schema, permits and effective key.
Runtime lock and closed permits block both jobs during switches. After
restart or a new accepted API the next firing repeats these checks.
A failed or interrupted command retains the intent marker. Under lock
reconcile the container, process exit and database effects before clearing
that marker through administrator recovery. Never count a skipped run as
success. Record both natural exits, API identities and next deadlines.
Disable these timers before any recovery to a non-game generation.

### OLD Test game API private HTTP recovery

If the private HTTP child loses the container environment when the protected
input is present, keep ingress closed. For OLDTEST-GAME-20261222 only, adopt
the reviewed control files without changing the registered plan or bindings.
Resume the same ordinary all session. Require all three migration checkpoints,
drained writers, the accepted Admin and the original Storefront. Only the
admitted API may be recreated privately with the additional serve option
`--no-reload`. Retain the read-only input and the final image layer.
Verify the actual HTTP child without logging values. Require private
readiness before egress and full storage readiness afterward. Unknown
recreation outcomes require reconciliation. Never replay SQL or manually
release the permit. After acceptance register the actual command and Compose
fingerprints before enabling the two game timers.
