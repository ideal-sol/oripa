# Storefront Contract Artifact

## Authority

The finalized Package Version Compatibility Policy is authoritative. Core
components share compatibility family major `2`; package bundle, OpenAPI
document, Platform, Application, and Site Schema versions remain independently
recorded in the release ledger and Artifact Manifest.

`manifests/storefront-contract-releases.json` is the machine-readable Alpha
release ledger. It records complete immutable history, the latest immutable
release, and either one pending next-version candidate or `null` after release.
The ledger never authorizes publication by itself. Artifact Release Lock,
exact-head Required Checks, and the task release gate remain mandatory.

## Exact Merged Main Publication

`.github/workflows/storefront-contract-artifact-publish.yml` is the only
canonical contract-only publication workflow. Dispatch is permitted only with
`publication_mode=contract-only`, the Source Task ID, and the Human-confirmed
exact squash-merged SHA. The input SHA is confirmation, not selectable Source
authority: the workflow requires its event ref and event SHA to be the protected
`main` ref and its current live head.

Before any package command, the authority helper verifies all of the following:

1. GitHub reports `main` as protected and its current head equals the expected
   merged SHA. A stale SHA, PR head, non-main commit, or arbitrary branch fails.
2. Exactly one internal merged PR has that SHA as its squash merge commit, the
   Source Task identity matches, and the reviewed PR head tree equals the merged
   commit tree.
3. The latest `policy-gate`, `quality-gate`, `security-gate`,
   `integration-gate`, and `ci-gate` runs succeeded on the reviewed head.
4. The checked-out `HEAD` equals the authorized merged SHA.
5. The release ledger contains one valid next-version candidate without a
   pre-merge `source_commit`, and GitHub has no Artifact with that version name.
   Any duplicate version, including an expired Artifact, fails closed.

The contract-only job runs the Client checks, builds the referenced Site Schema
dependency, and then runs the Testkit checks before building only the Public
OpenAPI, Storefront Client, and Storefront Testkit bundle plus
`artifact-manifest.json` and `SHA256SUMS`. The referenced Site Schema is not
republished. The job imports the packed Client runtime
constant and requires it to equal both the packed package version and bundle
version. API image build count is zero. API push, API Activation, Admin build,
Storefront application build, and Migration creation or application are also
zero. The workflow has read-only repository permissions and never commits to `main`.

The upload uses the immutable version as its name, disables overwrite, and is
serialized across the repository. A required downstream readback job downloads
the uploaded Artifact by exact ID, verifies the GitHub outer digest, safely
extracts the exact five-file inventory, reruns the bundle validator, and matches
the Manifest Source Commit, version, Client, Testkit, and Public OpenAPI digests.
The run succeeds only after readback. A partial upload or digest mismatch leaves
the run failed and never counts as publication success.

## Release Ledger Reconciliation

The Source Task records only contract and version intent before merge. It must
not predict the merged Source Commit or future Artifact digests. After the
dedicated workflow succeeds, a separate small Release Metadata Task and PR
records the Artifact version, exact merged Source Commit, Manifest SHA, Client
SHA, Testkit SHA, and Public OpenAPI SHA in the release ledger and clears the
candidate under the existing validator.

This separate reconciliation preserves one Task, one PR, protected-main
provenance, and immutable version history. The publication workflow does not
edit the ledger, does not open a PR, and does not push or commit to `main`.

After reconciliation, readback reconstructs its verification target from the
canonical `latest_immutable` record. It preserves the record's validated
`breaking_change` value, so a contract-breaking manifest has identical
verification semantics before and after the pending candidate is cleared.
Missing or contradictory breaking metadata remains invalid; non-breaking
records retain their canonical false value.

## GRADEATDRAW-20261214 Public-only Alpha transition

The alpha.62 Client/Testkit candidate follows immutable alpha.61. Public alpha.56
returns the grade recorded at draw time, including null for draws predating the
snapshot. A result's prize name continues to reflect the current correction.
Lineup grades continue to reflect the current setting. Although the wire type
is unchanged, this is a semantic break with release mode `contract-breaking`
and `breaking_change=true`.

Human approval is limited to this Source Task, predecessor, and exact Public
bundle. The release validator verifies the unmodified Admin alpha.50 and Webhook
alpha.48 sources and bundles, and the immutable Site Schema alpha.23 reference.
The synchronized-version rule continues to govern other breaking releases.
Publication, ledger finalization, Storefront adoption of the formal alpha.62
artifact, and environment activation are separate release steps.

## MIG-099 Canonical Rank Cutover

MIG-099 records the Human-authorized Rank Master and Gacha Rank Clean Cutover
as `contract-breaking` for the Alpha channel. Its pending artifact must set
`breaking_change` to `true`, advance the Public, Admin, and Webhook contract
versions together, and publish the matching Client and Testkit bundle. The
OpenAPI contract gate accepts this only for the exact documented authority,
scope, and alpha.29-to-alpha.30 transition on the Public and Admin surfaces.
It does not authorize other breaking changes. Storefront adoption remains an
explicit exact-pin update and separate UI implementation; no Runtime Activation
is performed by the artifact workflow.

## Immutable Alpha 24

STORE-SITE-034 adopted the canonical package-only `2.0.0-alpha.24` Artifact from
source `209252d9fcbad42090677f5a7bece52c5a5d3597`. It contains Client/Testkit
alpha.24, references Site Schema alpha.23, and retains Public OpenAPI alpha.23
with 54 operations. Its Manifest and file digests are fixed in the ledger.

Never rebuild, overwrite, replace, delete, or re-upload this version. The MIG-079
Payment source also used alpha.24 package labels but differs in OpenAPI, package
inventory, capabilities, exports, and operation count. It is therefore a version
collision, not the same Artifact.

## Payment Release

The canonical additive bundle `2.0.0-alpha.25` was published from source
`c1b55e8cc4e23b40c82372e739bc162604a53f2a` and contains:

- `@oripa/storefront-client@2.0.0-alpha.25`
- `@oripa/storefront-testkit@2.0.0-alpha.25`

It references, but does not rebuild or include, immutable
`@oripa/site-schema@2.0.0-alpha.23`. Platform and Application remain alpha.23.
The Public, Admin, and Webhook Payment contracts remain their canonical alpha.24
document versions. Advancing the package bundle does not rewrite unchanged
contract or Site Schema versions.

Canonical readback fixed these SHA-256 values:

- Manifest: `b9fcc89c4bcc97bcc86de0ef0613e283d0f90181f6b04167d6cb9a8bca2c4c21`
- Client: `881eacd845613d9976696d7fbcba68abf05bc2e19d6abf1ce211b7f13202be21`
- Testkit: `22e29b26c7daf608c2fbeeef85d6e8494ff8ff57c0efb1649209dc14d4f9205c`
- Public OpenAPI: `38761cf884c93b2a3f9b16c6718b88079a7c2c299d2335235609746f9b9b9397`
- `SHA256SUMS`: `fb68da2e7a3751459f393bc48d327e83d037bcca35d258eae08998ca0c26713f`

Alpha.25 remains immutable history and is never overwritten or republished.

## Payment Return Correlation Release

MIG-087 published the additive bundle `2.0.0-alpha.26` from exact Source Commit
`2dd1c7dbcf83b78f5d07fe3d965f9982d1f2fd05`. It contains Client and Testkit
alpha.26, Public OpenAPI alpha.25 with 64 operations, and references unchanged
Site Schema alpha.23. Platform and Application remain alpha.23; Admin and
Webhook changes are version metadata only.

Canonical Workflow Run `32821950630`, Artifact `9553537412`, Manifest, and
`SHA256SUMS` readback fixed these SHA-256 values:

- GitHub outer Artifact: `c1e7936ecec21dd80cd3395911c568ded060d3616b7eed20654582e47964a7eb`
- Manifest: `05ad837c3f4ebbf5875e4aed846d28df750c366cc5f4e3d8589799deea659e2e`
- Client: `80ebe7172fd4ca86fbcebe545cb2b18dfe4c3a76ccf9ad770b5291dd82225b3d`
- Testkit: `ca62c03bddc6a3a263f5853f512f0b085756744c23ab563365b0e6d7c8e53fde`
- Public OpenAPI: `888df7d36606aa05b599859ae27a0cd4343123d46cbbe9f4355f2f9fd649a6e5`
- `SHA256SUMS`: `6344d997fc77962e7891d2dee7a41b1f4f2e138c552b1548b060cbfe03f371a9`

Compatibility is contract-additive and Public OpenAPI `breaking_change` is
false. The ledger records alpha.26 as `latest_immutable` and clears `candidate`;
exact-pin adoption is GO, while Runtime Activation and Provider Browser E2E
remain deferred.

## Payment Grant Breakdown Release

MIG-088 published the additive bundle `2.0.0-alpha.27` from exact Source Commit
`856990ddeab266ee394d5e2750b689fb8211322b`. It contains Client and Testkit
alpha.27, Public OpenAPI alpha.26 with 64 operations, and references unchanged
Site Schema alpha.23. Platform and Application remain alpha.23; Admin and
Webhook changes are version metadata only.

Canonical Workflow Run `32833825150`, Artifact `9557923243`, Manifest, and
`SHA256SUMS` readback fixed these SHA-256 values:

- GitHub outer Artifact: `4b18a02767e44af7d9bc69690e2ba37133c7ad535a453a92d60c0ca02da46b10`
- Manifest: `a6b12bd35dfae03179baaa2981c6e90e483ba88a3f9245633510c49f2ea13283`
- Client: `31f3bc55a87150600a06c6abd2569835f67ee361f80cc1004082479fd851534f`
- Testkit: `32559b9c56e17fd86327b3ecf8311d878eb5ecb0d5344457c7e8ad8941f7ef57`
- Public OpenAPI: `cb4f6b8eae034776f5efcba12d7f2b1a2b2cec18a6103ad1208d24e8458f3333`
- `SHA256SUMS`: `31dad542a3f8b1423e84451f2dc8bffb3626d8145ab70c76a4b50da2c6eb4dd4`

Compatibility is contract-additive and Public OpenAPI `breaking_change` is
false. Public `PaymentGrant` adds the required Historical values
`limited_bonus_points` and `total_points`; existing operations remain unchanged.
The ledger records alpha.27 as `latest_immutable` and clears `candidate`, so a
same-version rebuild is rejected. Storefront exact-pin adoption is GO and
Runtime Activation remains deferred.

## Card UI Bootstrap Release

MIG-089 published additive bundle `2.0.0-alpha.28` from exact Source Commit
`06681c689eaba3458adb935753de128a4d12d57d`. It contains Client and Testkit
alpha.28, Public OpenAPI alpha.27 with 65 operations, and references unchanged
Site Schema alpha.23. Platform and Application remain alpha.23; Admin and
Webhook changes are version metadata only.

Canonical Workflow Run `32867602180`, Artifact `9570886895`, Manifest, and
`SHA256SUMS` readback fixed these SHA-256 values:

- GitHub outer Artifact: `7af368e92be29c396f77cab5f25e336ecdbc147067d2fbd1000ba3561a9fd339`
- Manifest: `2b9299baa5816a1ff65af147178bb76574411dbcaeda13d5242a32e38bfab6fa`
- Client: `7be14c543a1a1d69ad85af0549ddedce275ad86828c4e99dc90b6fc0af6a0a00`
- Testkit: `8bc1cd287d15a61c94694034b9ac5280f4b2e4f296d8a6de836ad64550bf0e94`
- Public OpenAPI: `41ebdddbd7c4edeedd36ad3810b2afa564495aa2d1c3e48a187f44c85deb85da`
- `SHA256SUMS`: `8e5d113274d4897d07c66ec613c6d1049e2b7fcdc5fa6b4441c69bda782d9349`

Compatibility is `contract-additive`, Public OpenAPI `breaking_change` is
false, and existing operations remain unchanged. The ledger records alpha.28
as `latest_immutable` and clears `candidate`, so a same-version rebuild is
rejected. Storefront exact-pin adoption is GO; Runtime Activation and Provider
Browser E2E remain deferred.

## Payment Resume JSON Request Release

MIG-094 published package-only bundle `2.0.0-alpha.29`. The Storefront Client
now sends the existing unpaid-payment resume operation as a JSON POST with an
empty object body, preserving the existing authenticated CSRF contract and
response shape. Storefront Testkit advances to the matching Client version;
Public OpenAPI alpha.27, its 65 operations, Site Schema alpha.23, Platform, and
Application versions remain unchanged.

The release does not weaken Browser Security middleware, create a Provider
session, alter the Payment state machine, activate an API Runtime, or apply a
migration. Resume eligibility adds only the initial `requires_action` plus
`UNPROCESSED` state pair for owned, unexpired Konbini and Virtual Account
Payments with an existing decryptable fincode HTTPS redirect; the existing
`processing` plus `AWAITING_CUSTOMER_PAYMENT` contract remains valid. Canonical
workflow Run `33084320143`, Artifact `9651612069`, and exact Source Commit
`5cde1e0a91151b584de8a63d19efd7b4a15e8ab1` produced these verified SHA-256
values:

- GitHub outer Artifact: `1e11a5f793ad009320b0a52cc83a14c9f1dd48ecaebc5fcb4e94c43973f7b97b`
- Manifest: `9e5059d1d098d435d16399d8ce7d60172befb1c2ffe979037bf93ae1c447423b`
- Client: `28e5756000847df3a1a27cf77be3da97beb4aef447486978ee74ecd979b425e1`
- Testkit: `1e976d1cd83c00e79c632636018c57461bc89940640d0de949568cc1769b0b56`
- Public OpenAPI: `41ebdddbd7c4edeedd36ad3810b2afa564495aa2d1c3e48a187f44c85deb85da`
- `SHA256SUMS`: `23a1afd8f69eacff43e5b0146259172e93754a542f88fa4294f52deec9c3a944`

The ledger records alpha.29 as `latest_immutable` and clears `candidate`, so a
same-version rebuild is rejected. Storefront exact-pin adoption is GO;
Platform API Runtime Activation remains deferred.

## Save Card Registration JSON Request Release

MIG-096 published package-only bundle `2.0.0-alpha.30`. Both Storefront Client
CSRF variants now send Card Registration Intent creation as a JSON POST with an
empty object body, preserving the existing endpoint, idempotency, CSRF, response,
and purchase orchestration contracts. Storefront Testkit advances to the matching
Client version; Public OpenAPI alpha.27, its 65 operations, Site Schema alpha.23,
Platform, and Application versions remain unchanged.

The release does not weaken Browser Security, add standalone registration
completion to the purchase flow, change Payment or Card authority, contact the
Provider, activate an API Runtime, or apply a migration. Card success and failure
return handling remains unchanged in Platform; the active Storefront must consume
the existing Platform-provided merchant return URLs when executing the Card.
Canonical api-only Workflow Run `33154172300`, Artifact `9678987823`, and exact
Source Commit `4a7703859473f0c3f5e317cfca454cb8dce401ae` produced these verified
SHA-256 values:

- GitHub outer Artifact: `f9c7e8f65b0121fc5d99d0b79292b8c1c43eb2046145c8112516b823ee955b6a`
- Manifest: `25667419d9db73a946f48ca1351f2c8b0e9fc1f371508efe2c44b9403852fe5a`
- Client: `f44e2da2d427621296f2bb27958ef7b20e217b5b07fbcf6cc342978e2ef9dae6`
- Testkit: `f349b6e07421507ccbdca9a6e0cbc07d79379b444fbe2119b1a92709319e8809`
- Public OpenAPI: `41ebdddbd7c4edeedd36ad3810b2afa564495aa2d1c3e48a187f44c85deb85da`
- `SHA256SUMS`: `5849402d1d7770751683c93d0dfd619edbf33eb7bd262094d6b3ce87948aa363`

The ledger records alpha.30 as `latest_immutable` and clears `candidate`, so a
same-version rebuild is rejected. Storefront exact-pin adoption is GO. API
runtime activation remains separately merge-first.

## Released 3DS-Verified Card Registration Contract

GOV-021 reconciled immutable `2.0.0-alpha.31` after the dedicated GOV-020
workflow published it from the exact MIG-098 squash commit
`ad078ecd1eebd68cd2443b347d387433177fd686` on protected `main`. Workflow Run
`33254741748` completed successfully on its first `workflow_dispatch` attempt
and produced the single available Artifact
`oripa-storefront-contract-2.0.0-alpha.31` with Artifact ID `9715454247`.

Canonical remote download and readback fixed these SHA-256 values:

- GitHub outer Artifact: `9e8921e7681abe52d3e5fba65e4fdf3186988df453fca4f39be86e811deb22f0`
- Manifest: `c11894fbfadaf3dd4e00c7f94973ede1bb00f580ece5e109d0118c74c3b69f74`
- Client: `0caf5e8ac829a1f13d1790298ba4a2fef3c50fe6ae11cad63329ab327cea40cf`
- Testkit: `932cc4cc6560aa595e01bb5d929320f8d2f70dda32d5a8dd70ec91e84acb8716`
- Public OpenAPI: `60a14073f7ee52d91b919c69fbc7444bf6afe391a887121bb4af5e45fbb85626`
- `SHA256SUMS`: `1a0a4295106e8e7bc951b9caf907c9cf844a913bf820e896312889ca3749a127`

The Manifest records `contract-additive`, `breaking_change: false`, browser-
compatible Client and Testkit alpha.31, Public OpenAPI alpha.28 with 71
operations, and referenced immutable Site Schema alpha.23. The Release Ledger
retains schema `2.0`, appends alpha.31 after unmodified alpha.30, sets the exact
alpha.31 record as `latest_immutable`, and clears `candidate` to `null`.
Artifact ID, Workflow Run, outer Artifact digest, and `SHA256SUMS` digest remain
in this canonical release record because the existing Ledger schema has no such
fields; the schema is not expanded during reconciliation.

Artifact Ledger reconciliation is GO. Artifact adoption and SITE-048 remain
HOLD until Human configures and read-only verifies the TEST/SANDBOX
`customers.payment_methods.updated` Webhook and a separate Platform Activation
Task applies Migration 000067, performs an API-only Build and Shared Preview API
Activation, and passes Runtime Acceptance. This reconciliation does not
redispatch or overwrite the Artifact and performs no Build or Activation.

## Released Account Security Contract

GOV-023 reconciled immutable `2.0.0-alpha.32` after the Account Security
publication workflow built it from the exact ACCT-001 squash commit
`4147487f8f1474d5261a12aa8a0ad124cebe922f` on protected `main`. Workflow Run
`33307134531` completed successfully on attempt 1 and produced the single
available, unexpired Artifact
`oripa-storefront-contract-2.0.0-alpha.32` with Artifact ID `9730828197`.

A fresh canonical remote download and readback fixed these SHA-256 values:

- GitHub outer Artifact: `e891ea105a03bc3e484d06ff837730d2c0f24ab5d7df887a3a7040011b8a6744`
- Manifest: `263955a5521a863635bf6ad23d604e52b1319e84052178288bad7b7c308de564`
- Client: `5d00dd111914d4bd6da248c99b98fcc697eb1507092fe6757015745e73856ad8`
- Testkit: `6124a6ac5837984eda60fdada0dae98fa24f28285ed674b7197f3b64bd7095be`
- Public OpenAPI: `9670bc769080da605c97cb9849b61f342cf0111bc39e91c09dbbf62fc4bcc720`
- `SHA256SUMS`: `755c4a752250edc77da01d6dd7c2b7ef781aa3cfc55b696be47c760517bd4237`

The Manifest records `contract-additive`, `breaking_change: false`, browser-
compatible Client and Testkit alpha.32, Public OpenAPI alpha.29 with 74
operations, and referenced immutable Site Schema alpha.23. The Release Ledger
initially retained schema `2.0`, appended alpha.32 after unmodified alpha.31,
set the exact alpha.32 record as `latest_immutable`, and cleared `candidate` to
`null`. Its Artifact ID, Workflow Run, outer Artifact digest, and
`SHA256SUMS` digest remain historical readback evidence in this runbook.

The later fresh semantic readback found that the packed Client
`package.json.version` is `2.0.0-alpha.32` while packed
`dist/constants.js` exports `STOREFRONT_CLIENT_VERSION` as
`2.0.0-alpha.31`. The transport therefore sends the old
`X-Oripa-Client-Version`. Alpha.32 remains published and immutable: it is never
deleted, overwritten, rebuilt, or republished. Its ledger `handoff_status` is
`retired`, meaning published but non-adoptable.

GOV-024 repaired Client package/runtime/header coherence and reserved
`2.0.0-alpha.33` as the next package-only candidate. Repair PR #428 merged as
`b42a1a45276fce69b282c183cfc5675a2d6d9be5`. The first publication Run
`33317049114` failed before upload because the referenced Site Schema had not
been built before Testkit typecheck; it produced no alpha.33 Artifact. GOV-025
added that dependency order without changing a package or contract and merged
as `9867c1ea50140efd1eff7a652d3da5bd36665e1d`.

Canonical publication Run `33318307918` attempt 1 then completed all authorize,
publish, and readback jobs from that exact protected `main` commit. It produced
the single immutable Artifact `oripa-storefront-contract-2.0.0-alpha.33`, ID
`9734141503`, with GitHub digest
`sha256:734b8e36fef261b72ab8013a0656c4a2ca3f1a6c8ea472d817c3b3ae7410e58c`.
A separate fresh download fixed these SHA-256 values:

- Manifest: `b6522d16230734ea7f4604be59a2585c29bcf03a2b447269e824e712759d893c`
- `SHA256SUMS`: `10252bf2cb15f80e2c26fd329c15092517d667267a9cc105ab74b9f5c3649328`
- Public OpenAPI: `9670bc769080da605c97cb9849b61f342cf0111bc39e91c09dbbf62fc4bcc720`
- Client: `846b0e036ebf76dd46ab1a2c9d6b67b786f9d2dfe5672d8b3a0eb31b7ad675a2`
- Testkit: `720d8cc6a0b1c786267de34af0f1fddefc5a517d5d064491f4a78af2e492df4d`

Fresh semantic readback imported the packed Client and made an actual transport
request. Bundle, Client Manifest, Client package, runtime constant, actual
`X-Oripa-Client-Version`, Testkit Manifest, and Testkit package all equal
`2.0.0-alpha.33`. Public OpenAPI remains independently fixed at
`2.0.0-alpha.29`, the same hash, and 74 operations. The ledger appends this
released record, minimally records its Run/Artifact/GitHub/checksum evidence in
`publication`, sets it as `latest_immutable`, retains alpha.32 as `retired`, and
clears `candidate` to `null`.

The validator requires:

1. A pending bundle to be exactly the next Alpha sequence after the latest immutable bundle.
2. Published package versions to equal that bundle version.
3. Referenced Site Schema version, digest, source bundle, and source tree to match immutable evidence.
4. Public OpenAPI digest and operation count to match the declared additive contract.
5. Client minimum Public API, required capabilities, Testkit dependencies, and operation count to match.
6. Client source package/runtime versions and the transport version header to remain coherent.
7. Packed Client package/runtime versions and packed Testkit package version to equal the bundle version.
8. The Artifact inventory to contain only Client, Testkit, Public OpenAPI, Manifest, and checksums.
9. Alpha.33 and later immutable records to contain valid Run, Artifact, GitHub digest, and `SHA256SUMS` evidence.
10. A settled ledger with `candidate: null` to reject a second publication attempt.

## Validation And Publication

```bash
python3 scripts/release/storefront_contract_artifact.py validate-source \
  --repository .

python3 scripts/release/storefront_contract_artifact.py build \
  --repository . \
  --source-commit <full-head-sha> \
  --output <new-empty-path>

python3 scripts/release/storefront_contract_artifact.py verify \
  --repository . \
  --output <artifact-path>
```

The dedicated post-merge workflow requires a pending candidate and builds it
only from the exact current protected `main` head. A missing candidate fails;
an existing Artifact with the same immutable version also fails rather than
skipping, overwriting, or republishing it. After the separate reconciliation PR
sets `candidate` to `null`, no further publication is authorized until a later
Source Task introduces a new next-version candidate.

Publication, Registry publication, Storefront adoption, Runtime deployment,
Migration application, Provider integration, and Production remain separate
states. A released Artifact is read back from the canonical GitHub Artifact,
rehashed, and compared with its Manifest and `SHA256SUMS` before GO.

## Pending SMS Phone Ownership Contract

SMS-001 reserves immutable bundle `2.0.0-alpha.35` as the next additive
contract candidate. It advances Public, Admin, and Webhook contract metadata to
`2.0.0-alpha.31`, publishes matching Client and Testkit packages, and adds the
`identity.sms-phone-ownership.v2` compatibility capability. The candidate adds
delivery lifecycle, retry timing, verified phone metadata, generic ownership
conflict, and SMS-required fulfillment contracts without adding operations.
Provider credentials, real SMS delivery, Runtime Activation, and Migration
application remain deferred and are not authorized by Artifact publication.

## Storefront Handoff

Storefront adoption pins the formally released immutable Artifact by exact
tarball and digest. It must preserve predecessor alpha.25 and rerun Site-specific
compatibility checks. Canonical normal return is
`/points/purchase/thanks?pid={Payment.id}` and failure/cancel return is
`/points/purchase/{PointProduct.id}?pid={Payment.id}`. Storefront always uses
ownership-checked `getPayment(pid)` as status authority. Card and PayPay may poll
`created`/`requires_action`/`processing` every 2 seconds for at most 30 seconds,
respecting `Retry-After` or `retry_after_seconds`. Konbini and Virtual Account
read state with `getPayment` and resume an eligible existing redirect only after
User action through `resumeUnpaidPayment`; they do not treat `next_action.url` as
durable. Runtime activation is not required for exact-pin Artifact adoption;
Provider Browser E2E remains HOLD until the Payment Backend source and Migration
`000065` are active in the target Runtime.

## Released Canonical Rank Contract

GOV-027 reconciles immutable `2.0.0-alpha.34` after the canonical publication
workflow built it from the exact MIG-099 squash commit
`576c35137946e5effcda63d6bf750d5ecc41150f` on protected `main`. Workflow Run
`33395772059` completed successfully on attempt 1 and produced the sole
immutable Artifact `oripa-storefront-contract-2.0.0-alpha.34`, ID
`9759273312`, with GitHub digest
`sha256:c6927b367f9d1ad1a5602792873da481405dc8c3d9c1ba12bbca1954c4e4c8fb`.
Fresh readback verified Manifest
`42f4bee68b787dac16d07accee1c6154c7cea392c521c41b14461d6b56221464`,
`SHA256SUMS` `555ae3637e71a57bff447aa084d21e649b598c878f64766b9f044d1e59f75355`,
Public OpenAPI
`27d0cdcee9194989058573d7e198066fa4af62017a0f301117ea4af034e733f0`,
Client `3363ebf849e3c7165b89ea9f037c681ab889d16539ce290383cad41d31c134c6`,
and Testkit `07916ff69e2e6882aa0e62ee676a65652382413f14f65459ba4e773a41f8a440`.

This is an exact-pin, contract-breaking release. It replaces the old public
`RankDisplay` presentation with the canonical Rank response; old `RankDisplay`
compatibility is intentionally not provided. Storefront must adopt the exact
alpha.34 Client/Testkit Artifact and implement canonical Rank presentation,
lineup image, `show_total_stock`/`total_stock`, Draw-result Rank snapshot, and
video playback before it can use the new Platform response.

Shared Preview Platform Activation is HOLD. The active Shared Preview Storefront
is exact-pinned to alpha.33 and reads `ranks[].id`, `name`, `code`, and
`prizes`, which are absent from the new canonical response. In addition,
`test.luxe-pack.biz` and `luxe-pack.biz` currently route `/api/v2` to the same
API upstream; a Preview Platform deployment could therefore change the
Production-facing API. No Preview migration, API/Admin activation, routing
change, or Production operation is authorized by this release reconciliation.

## Immutable Alpha 36 — AGENCY-004A / REL-036

AGENCY-004A Source PR [#475](https://github.com/ideal-sol/oripa/pull/475) merged
as `aa5049f7efa63e9cff67b10d93e768b4006b0c09` after reviewed head
`80f589fad90b9d8a61220792f84a390aaa0901f4` passed all Required Checks and
exact-head self-review. The dedicated contract-only workflow
[34188731627](https://github.com/ideal-sol/oripa/actions/runs/34188731627)
published and read back immutable Artifact `10041438541` without overwrite.

- Bundle / Client / Testkit: `2.0.0-alpha.36` (contract-additive, not breaking).
- Public OpenAPI: alpha.32 / 76 operations; Admin and Webhook remain alpha.31.
- Site Schema: existing immutable alpha.23 reference, not republished.
- Outer SHA-256: `5e6dba27ce3745bbbec27d662f2e271dafec63eded0c0f5d11788b69c7298e2e`.
- Manifest SHA-256: `101ec49daf4e30bcd2fecd10e3314d96604bd86ea0f6029de4b5fc2bf0a39292`.
- Client SHA-256: `1f1b096c5e807ea89d1e316755c5f51d80a8aab7fb9597a775e20c2e7a3c84b9`.
- Testkit SHA-256: `9b8a4b41a5b60efc6e6869ac9b9ecfea8a36119fff3244662ce83ead3eae4a82`.
- Public SHA-256: `18233166690c6433582f3528f09e329d7cd0ea5c62d14e86faccbc8072810d9a`.

REL-036 generates the ledger entry from the verified five-file bundle and GitHub
metadata, preserves all historical records, sets latest immutable to alpha.36
and clears candidate. Historical candidate validation is exercised in isolated
test fixtures; the settled source rejects another publication attempt. The
Artifact Release Lock remains held through reconciliation.

This release adds anonymous `validateAdvertisingCode`, optional
`advertising_code` on registration and Google/LINE login start, and typed Client
and Testkit support. It does not implement Storefront cookies, URL query keys,
consent UI, or exact-pin adoption. Follow the
[AGENCY-004B handoff](../reporting/agency-attribution.md).

AGENCY-004A separately activates only its approved old Shared Preview API and
nullable migration075; this metadata task has Activation `none`. Admin/Agency/
Storefront activation and Production mutation are 0. The earlier alpha.34
release's historical hold does not grant or change runtime authority for either
task. No Stable Tag or Release is created.

## Released Contact Reply And Follow-up Contract

CONTACT-20260920 PR [493](https://github.com/ideal-sol/oripa/pull/493) was
squash merged at `b63c37edac755f782f09ca5b18255fb71cee300b`. The reviewed head
`9dfbbece3e522b39641c1a1600f55ab8cdb07479` has the identical tree. Canonical
contract-only Run [35511375394](https://github.com/ideal-sol/oripa/actions/runs/35511375394)
published immutable Artifact `10606100530` and passed downstream readback.
REL-037 reconciles the ledger, preserves every predecessor record, sets latest
immutable to alpha.37, and clears candidate. This is not a registry publication.

- Bundle / Client / Testkit: `2.0.0-alpha.37`, contract-breaking.
- Public / Admin / Webhook contracts: `2.0.0-alpha.33`; Public has 76 operations.
- Site Schema: immutable `2.0.0-alpha.23` reference, not republished.
- Outer SHA-256: `a196e21b61cef71329312cc057b4376fd6919c2a877492f6852f09006a0ac611`.
- Manifest SHA-256: `064b178c9781ef706855baaedeaa8aa7836214a36c9f8ecd78b1044551d5c293`.
- Client SHA-256: `1ac4ac93fa992eba0787015d9f115d52e449ec31d157662bb336e8e19af46f1c`.
- Testkit SHA-256: `427687cc1fdee2acda012ef84a6deaf94e6fe947250b0439759deba008479e06`.
- Public SHA-256: `08a170fbb27a452d02532a2d066aca1203f25db6f0ff528e5c2fdbf847b22cbd`.
- SHA256SUMS SHA-256: `23b40d44cc4e56d3bd23a7dddb51007667d56c3d16b1862d0b99c746d83b4594`.

The next Storefront task downloads this exact Artifact ID, verifies the outer
digest and five-file inventory with the canonical readback helper, then pins
`oripa-storefront-client-2.0.0-alpha.37.tgz` and
`oripa-storefront-testkit-2.0.0-alpha.37.tgz` by exact local tarball plus digest
using its existing dependency/lockfile convention. No range, mutable latest
download, rebuild, or registry substitution is authoritative. Keep the existing
Site Schema alpha.23 tarball and digest. The current Site checkout pin was not
inspected in this Platform phase.

The Storefront `/contact` route already required login before this change.
Platform now aligns its API authentication boundary with that existing behavior.
Next-phase work adds an optional read-only inquiry ID field populated from
`/contact?inquiry_id=<Public ID>`, sends optional `inquiry_id` through the canonical
content-contact Client, and supplies `idempotency_key` in submission options.
Retain one key for retries of the same operation; use a new key for a new explicit
submission. Preserve the existing login redirect and verify the full Contact
return path/query survives login. Omit an empty inquiry ID and preserve ordinary
new inquiries. Do not add independent HTTP types or a new login restriction.

Migration `2026_10_02_000076_add_v2_contact_reply_and_follow_up.php` is retained.
The date prefix follows the existing 000075 filename (`2026_10_01`); Laravel
orders full migration names lexically and does not schedule execution by date.
The date is not an application timestamp. No migration body or timestamp policy
was changed during finalization. Prior isolated tests remain valid; shared Test
and Production application are not performed by merge or publication.

API/Admin/Contact Mail Worker activation, shared Test migrations, Provider mail,
Browser Login, Storefront Source edits, and all Production operations remain
unperformed. In particular, publishing this Artifact does not activate the new
`contact.reply.email.requested` consumer or touch legacy Outbox records.


## Released Contact Prefill And Required Phone Contract

PREFILL-20260924 PR [496](https://github.com/ideal-sol/oripa/pull/496) was squash merged as `e16f65504dc5286de2fcd70988b770d1a16d1eaf` after fixed-head review and all Required Checks passed. Canonical contract-only Run [35946192378](https://github.com/ideal-sol/oripa/actions/runs/35946192378) published and read back immutable Artifact `10786577343`.

REL-038 preserves all immutable predecessors, records alpha.38 as latest immutable and clears the candidate. Client and Testkit are alpha.38; contracts are alpha.34; Site Schema remains the existing immutable alpha.23. Phone is required for new and follow-up Contact requests. Current User session adds display_name and registered email; current verified active phone uses the existing SMS status operation. No Account/SMS mutation or reply-recipient change.

- Manifest SHA-256: `585cb98b83f7396b2f1a214c24c039dfadedc6f29667b471aa5902951045ddd1`.
- Client SHA-256: `caf546a8797d844dbd4661ae5e5a30ac9ddf86c4d0f946bd8fffa144e3d215b1`.
- Testkit SHA-256: `8b7d75a8d0c64f841709a852a5b71235f2e6cf3342175d134fc9b758b861e7fc`.
- Public OpenAPI SHA-256: `ded40adeae1998ed26169c469c8c40492a6ff677b0e6777d904221f326fa0077`.
- Outer Artifact digest: `sha256:2d2e041eb1e1aefee44ebe2a1dcd4395c66f26dd078d92bffa2785862dddc067`.
- SHA256SUMS SHA-256: `e7724d0d0814cd7f135139870c44f2c31ed7bffbd3a46b0e2e1ce4089785c770`.

This metadata task performs no Runtime Activation. OLD Test adoption and acceptance belong to the authorized Contact prefill task; the required-phone Storefront precedes the API tightening. No Production activation or real Admin reply mail is authorized here.

## Draw Representative Presentation and Full Results Release

DRAW-20260925 (PR #506) publishes additive bundle `2.0.0-alpha.40` from
exact protected-main Source `dadf79f3b0b2409a57e41b10a83c7b6570ea3507`. Public OpenAPI alpha.36 retains
76 operations; Client/Testkit are alpha.40; Site Schema remains referenced
alpha.23. Admin/Webhook remain alpha.34. New Draw responses persist one
optional nullable `presentation` and all ordered `results` (up to 1000).
Existing video prerequisites and the high-Rank filtered/capped summary stay
unchanged. Legacy responses are not backfilled. See the Draw operations
README for the Storefront state machine and no-fallback requirements.

Canonical workflow `36089413205` and Artifact
`10845475225` passed upload/readback and independent readback:

- GitHub outer Artifact: `3c5b35542cdaf7ed636aa0e7376e39d96463115ea14600c293d30d011e70b0e9`
- Manifest: `5fba7399e21cff0226e9ae43a9a3fa73dc7c61a0716ce00787b0f4b931778a59`
- Client: `724ff53616a5c05fd73a0570fd2c1455fc762a64bfa9936e61b73131ed5d2d99`
- Testkit: `555705b61664116144da8b7ea3a87dca1ff0066e4b027bdbba87e2e7750b052e`
- Public OpenAPI: `b469064b322d99b125995031aadfe765907651e014c003ccc82997a91843cd23`
- `SHA256SUMS`: `0388b497e2f5e559de599949996cb1b1f1a22fb35e8f39f8e5fbf7a9ecce398b`

REL-040 records these exact immutable bytes, preserves every predecessor, and
clears the candidate. No registry publication or same-version rebuild occurs.
Storefront exact-pin implementation may proceed. OLD Test API activation is
deferred and required before integrated browser acceptance of this behavior;
artifact handoff does not require changing the shared runtime. Production,
ENV/Secret/Nginx, schema and migrations remain untouched.

## Shipping-only Prize Rights Release

SHIPONLY-20260926 PR #510 publishes additive bundle/client/testkit alpha.41 from
protected-main Source `e2b30805704ed5b9c3fd54492fb86f8b8549bde5`. Public alpha.37 retains 76 operations;
Admin alpha.35 adds the setting to create/update/read, Webhook remains alpha.34,
and immutable Site Schema alpha.23 is referenced unchanged.

Canonical workflow `36223277643`, Artifact `10900150259`
and independent exact-byte readback PASS. No existing Artifact is overwritten.

- GitHub outer digest: `6d4cf321249d46145f22ce9551ba709a51dd59453ccbe0bd5004d0782d2dfb50`
- Manifest: `b3c7d2a28c0c8332eeea90ac43876245baf4a1e4ce6b7d4f646124212d99f7ee`
- Client: `3565505ed851df91a1ee4b9eeef1a94caae706a6b47725ef1472e5d5048f6f72`
- Testkit: `56892eafca206e8f504144937169a7ed2974da6f14082347616abafda013bd59`
- Public OpenAPI: `2ef9d4d085ad29e4073f6e963d93b68b9e1ecfd8000dc84a330a8a016f30be4b`
- SHA256SUMS: `fd6601d8e73abda53188d198f5a1a200bc545ca9143b67510f8bdef37a817c81`

Storefront uses `GachaDetail.prizes[].shipping_only` from Published Version
before Draw and `UserPrize.shipping_only` from acquired Snapshot afterward.
Exchange UI follows `allowed_actions.point_exchange`; the added
`unavailable_reason=shipping_only` never replaces existing higher-priority reasons.
Shipping/selection still require existing conditions. Do not infer the flag
from exchange points. Exact-pin this Artifact; Storefront UI and Human browser
acceptance remain separate. OLD Test activation/migration is independently
verified; release metadata alone is not runtime activation evidence.

## Login Gacha contract release — REL-042

Human-authorized STOREFRONT-LOGIN-GACHA-20261002 publishes the pending alpha.42
candidate from current protected main `2918db8d960380084fa02009a9de15891e1a9d04` (source PR #531,
LOGIN-GACHA-UI-20261002). Canonical workflow 36966883737 publishes
Artifact 11210051800; workflow and independent readback pass.
Client/Testkit alpha.42, Public alpha.38, 78 operations; immutable Site Schema
alpha.23 remains referenced. `listLoginGachas` and `getLoginGacha` are added;
all 76 predecessor path contracts are unchanged. Eligibility remains private.

- outer_sha256: `fd3e9cb6a6567c087ae3b77527f043703691afe9399672727c76563b02f066c4`
- manifest_sha256: `dc3ebabd16a52f21b226d55cafeba6ed548f5d15b9f0e9e67557cc341b76b346`
- client_sha256: `e3d7c83da5289298099c6f3d91f2081180720680f2f6add30cd38fb1878922fc`
- testkit_sha256: `da3ae837df68cc5502b9440213ac5267b76c2028c39297b8ff3cfa2b2c9d566c`
- public_openapi_sha256: `fddb22735a1dff423562b10d9545391ccca4f9a6a13b805cb68df44445ef024a`
- sha256sums_sha256: `c582b60105f4b05bb9d0882ad29ad7a5c0ce00b7cdb4902254fd34752aec1f57`

All predecessors including alpha.41 remain immutable. This reconciliation clears
the candidate and records exact publication bytes. No runtime activation,
Provider, business logic, migration, Production or NEW operation occurs.

## First-user 24h per-product contract release — REL-043

Human-authorized CONTRACT-20261005 PR [540](https://github.com/ideal-sol/oripa/pull/540)
was squash merged from reviewed head `e54aff48ac53ba687c1ee9877cab7dbd0538a9b4`
to exact protected main `0ce41ab473fd5a4fb44773041ae097ffb40b14ce` after all
Required Checks and fresh fixed-head self-review passed. Reviewed and merged
trees both equal `2cfc6b0b7c84ab57520dba80cf37ba4677958888`; content diff is zero.

Canonical contract-only workflow
[37319224331](https://github.com/ideal-sol/oripa/actions/runs/37319224331), attempt 1,
passed authorization, publication and readback. Immutable Artifact `11349442812`,
`oripa-storefront-contract-2.0.0-alpha.43`, is the sole published alpha.43
authority. Independent exact-ID readback also passed outer digest, five-file
inventory, inner checksums, manifest, package and Public OpenAPI verification.

- outer_sha256: `53fb939978eabbf9b636369b15c81369d18305890891715f7bbd864e9b197d14`
- manifest_sha256: `1951edf44ef275e3c9bf85ac0ce1417a27bc64e982a607d0a72e49186eb09e74`
- client_sha256: `9f14026a53d24413d860975d5c012988a5381771600b81e8309e5119a10792b0`
- testkit_sha256: `d5bb5b0d785437e0f400b369ff97663a6c69d4a329c1b82710017087a92af9fb`
- public_openapi_sha256: `37cdeb7a214d42f0f69458d578a81c5c7869132e2a6cbd02ca8d150f1abf6faa`
- sha256sums_sha256: `c7027c25f1a9c8070061ff75767e9483eef7732c9ab2240c7d787b89b6487fac`

Client/Testkit alpha.43, Public Contract alpha.39 and 78 operations are recorded
as `contract-additive`, `breaking_change=false`, `handoff_status=released`.
The predecessor is alpha.42; immutable Site Schema alpha.23 is referenced, not
republished. Required `first_user_offer` remains response-only additive using
the canonical marker, with unchanged state, expires_at and as_of semantics.

This metadata-only reconciliation appends alpha.43, updates `latest_immutable`
and clears `candidate`; alpha.42 and all earlier immutable records are preserved.
Publication is complete, but the REL-043 reconciliation PR remains open for
Human review. Storefront adoption must wait for its subsequent approved merge.
Artifact Release Lock remains reserved through that review. Never rebuild,
overwrite, delete/reupload or substitute this published version. The prior
local-only alpha.43 bundle is not publication authority.

No Storefront integration/pin/PR, PR #139 mutation, OLD Test deployment, runtime
activation, migration execution, Production or NEW operation is performed.
Rollback requires a reviewed metadata correction or new-version source change;
it must not rewrite the published Artifact or immutable predecessor records.

## REL-052 — LINE alpha.52 formal publication

R3 / Strict Change / Application Runtime Activation none; Issue none.
Source PR665 squash8d56c5e1d450e4bc9ee07c1c97886aad054c02ee.
Canonical publication authorize/publish/readback and independent readback PASS.
- artifact_id: `13742019147`
- artifact_name: `oripa-storefront-contract-2.0.0-alpha.52`
- workflow_run_id: `42772928571`
- outer_sha256: `c08147d9dacc5c78c4edd7f548c3ad66fca9affbed432b47cb216609150cb4dd`
- source_commit: `8d56c5e1d450e4bc9ee07c1c97886aad054c02ee`
- artifact_version: `2.0.0-alpha.52`
- manifest_sha256: `72bd3b18fb36bac68b948e4f936a7b64fce03cc1de95df1b3eedc826e54cee54`
- sha256sums_sha256: `f5574339a423a75eeaacd73bd702071217dd89438a16fad4ec01f2611e4bdef0`
- public_openapi_sha256: `74101c0195be55d8ad63be342e009814d958d4160eb3d1bd75686965765b8c9a`
- client_sha256: `1f436091bc3c2a7dbb284a1275d61a053bb372d7134ef425f14427691c330341`
- testkit_sha256: `c154643dc017a861a451baf0f7c3ec223aa5be21ecf54109bad925b2fa8e5f5d`
- workflow_run_attempt: `1`
- workflow_url: `https://github.com/ideal-sol/oripa/actions/runs/42772928571`

Client/Testkit52, Public48, Admin/Webhook47, referenced immutable Site Schema23;
contract-additive, breaking_change=false. Append actual measured record52,
latest_immutable52/candidate=null; preserve all31 predecessors unchanged.
No Source/package/code/contract/security exception changes. Never rebuild or
overwrite this version. Release Metadata PR requires its own Required5 and
Strict Fresh Self-review. Artifact Release Lock held through reconciliation.
Runtime/ENV/Secret/Worker/Timer/real DB/Docker image changes0. Local Build0;
publication dispatch1/attempt1. OLD Test adoption uses the exact Artifact ID,
outer and inner digests and separate API/Admin release authority and acceptance.
Source107 operational migration and Admin663 deployment/screens remain separate.

## REL-053 Paidy alpha.53 reconciliation

Existing canonical contract-only [run 45326759914](https://github.com/ideal-sol/oripa/actions/runs/45326759914), attempt 1, succeeded for Source PR #721 at `35a3d916659056e4a989b79e8cf9381ac784603c`. Reviewed head `04ff910d3cf38b43951721c7fdcd1f9c5a040019` and merged source share tree `e0117f65f8f399af58f4124a39901422b97d0550`. Exact-ID readback reuses Artifact `14890066930` (`oripa-storefront-contract-2.0.0-alpha.53`); no rebuild or republication.

- outer_sha256: `b158ddd2e285ebe79cd31042f35bf4fe98a104113e452132b2b63a01685e53b9`
- manifest_sha256: `0dc74f7217b8ae72eb64fc405efc5b3aca051bde82c7282222fef4defd38a2c4`
- sha256sums_sha256: `0458d887410b0f55a441f80737702507b572bbda57f1162933b8151878487071`
- public_openapi_sha256: `73892b2b3a99564d7a84a73c52a30590706afc1167ba0ad79823d51d38aeebf7`
- client_sha256: `ea25f983550d9c91d4782d571f8a854712de9939a809f9b853702a07184de131`
- testkit_sha256: `ae71263d21fd0e30943649f85147dd3ee72e021bfdce401dff13b303c9f15f00`

Referenced Site Schema alpha.23 remains `b4ca0ddb0ec8a6f4bda6dfec40fb5f3f5098a837160310be64de97cab36740c2`. Public alpha.49 has 94 operations; Admin/Webhook alpha.47, Client/Testkit alpha.53, contract-additive, breaking_change=false. All 32 predecessor records remain unchanged; latest_immutable is alpha.53 and candidate is null.

This metadata reconciliation does not alter the pinned Paidy OLD Test Source, Artifact, Authority, Candidate/Envelope or runtime procedure. LINE CV PRs #723/#255 and alpha.54 remain outside scope. Runtime Activation and migrations are zero. Incorrect metadata requires a reviewed correction; immutable Artifact bytes and history must never be overwritten.

## REL-054 LINE friend conversion alpha.54 reconciliation

Canonical contract-only [publication and readback](https://github.com/ideal-sol/oripa/actions/runs/45406520533) succeeded for PR #723. Reviewed HEAD `c8f033218b6b48e8fd77cf5e694a81692c8dc4b2` and squash Source `457ca5edd918441368717e4974f588dcf0079bba` share Tree `9009a802a905cfc50a970ff05e3136dff8ab2241` with content diff zero. Human explicitly maps historical implementation Task `LINECV-20261120` to formal processing Task `LINE-FRIEND-CV-20261120`; the latter identifies the published Manifest and canonical workflow input.

- artifact_id: `14926246450`
- workflow_run_id: `45406520533`
- workflow_run_attempt: `1`
- source_commit: `457ca5edd918441368717e4974f588dcf0079bba`
- outer_sha256: `5c198214e0ebf989a68280897c832a06f27ecaaaf09ee18c4d07300314f6fb7a`
- manifest_sha256: `a7cf5e66d5e9ca883a35a90fc7c99716cc63a8d9d0198449dab67a1f9d36f3ab`
- client_sha256: `5e67bb1dfad593a735d132eb646673c87406209ce8bd19aa049a71a432bf1a91`
- testkit_sha256: `f98f313c3d1441f46bc66f97f4d89555a1b6f7bb74a4b89bd2f7add8eba65eb2`
- public_openapi_sha256: `e78444e7671b3bc5a21d0702a298965ec43c3bfc9690941081f599c048b739ac`
- sha256sums_sha256: `b214c82d2aef8516e4e12dee6fe7f0e921694da2e7d84d0e63e8abcde80dc7ef`

The exact five-file Artifact is `oripa-storefront-contract-2.0.0-alpha.54`. Client/Testkit alpha.54, Public alpha.50 with97 operations, Admin/Webhook alpha.47, referenced Site Schema alpha.23. All94 Paidy predecessor operations are retained and only pending/claim/delivered for LINE friend conversion are added. Release mode contract-additive; breaking_change=false. Packed Client runtime version, version header, package inventory and checksums passed canonical publication/readback.

All33 predecessor immutable records are preserved; latest_immutable is alpha.54 and candidate is null. Artifact Release Lock is held through metadata merge/readback. Storefront adoption is a separate PR #255; its merge and Runtime Activation require subsequent Human approval. Runtime, operational Migration119, ENV/T/GTM/worker changes are zero. Errors require reviewed metadata correction, never immutable Artifact replacement.

## REL-055 Stripe card alpha.55 reconciliation

PR #744 squash `8696021fb45b968ff2f77aa8915e2ab967764adf` and reviewed HEAD `c0105b6f88fe88bd4acd297490a6eb2081917d1e` share tree `328645008ed48398c19f3ac1d6c7015501a220f9`. Human confirmed that squash as publication Source. The five Required Checks passed on the merged Source. Migration 000120 is permanently allocated to Stripe checkout. Operational migration applications and Runtime Activations are zero.

Canonical [publication and exact-ID readback](https://github.com/ideal-sol/oripa/actions/runs/45974755687), attempt 1. Independent readback verified the outer digest, five-file inventory, Manifest, SHA256SUMS and packed contracts.

- artifact_id: `15185489903`
- artifact_name: `oripa-storefront-contract-2.0.0-alpha.55`
- artifact_version: `2.0.0-alpha.55`
- client_sha256: `f1cb940e1e712fc7e2d41d3a63595d289fc084d4299205454169972dd6e2e6b6`
- manifest_sha256: `1b819d2401ef23bb19fa0747eec5419b703082809fba35853dbe9267911cca2d`
- outer_sha256: `425d7d945f51e589d75cb49275d9a16d5149c7d6ac29c46b62dbf5d4ea746cb9`
- public_openapi_sha256: `c6b772ec130d18e2293cd0d23b44a7aa922abcf91ffeedc868e519e58bc626a1`
- sha256sums_sha256: `58fd9d86624c1cd6203ef8d7326510f7e76c003f2e00c8c47491ea7ecc086fa7`
- source_commit: `8696021fb45b968ff2f77aa8915e2ab967764adf`
- testkit_sha256: `3d94069ddeeba8fa59ccc893d07fde59731544cec8d3ad7f8a85af4f2c887cac`
- workflow_run_id: `45974755687`

Client and Testkit alpha.55, Public alpha.51 (100 operations), Admin and Webhook alpha.48. Site Schema references the prior alpha.23 bytes. All 34 predecessor records are preserved. The ledger records alpha.55 as the latest immutable release and clears its candidate. Storefront adoption uses the recorded exact Artifact. Metadata corrections require review and preserve immutable Artifact bytes.

## REL-056 pending payment notice alpha.56 reconciliation

PR #747 squash `536a02e8f600c1ee68696245f9133558601973f8` and reviewed HEAD `80a68de56de646d1a39c45a8ab63cf42ebe7ce31` share tree `c6ff3ab8465a406a8d654df491d806059c44341d`. Human confirmed that squash as publication Source. The five Required Checks passed on the merged Source. This change adds no migration. Operational migration applications and Runtime Activations are zero.

Canonical [publication and exact-ID readback](https://github.com/ideal-sol/oripa/actions/runs/46023659050), attempt 1. Independent readback verified the outer digest, five-file inventory, Manifest, SHA256SUMS and packed contracts.

- artifact_id: `15210212345`
- artifact_name: `oripa-storefront-contract-2.0.0-alpha.56`
- artifact_version: `2.0.0-alpha.56`
- client_sha256: `86f1a7b3a4495993ba4d3c9c366d00b0f2b443eebc8cfb02dd2f0a10d4686220`
- manifest_sha256: `ca4b577f9c25d33269a002f2899ddd72498678aaf666417e628d5ed59b12531b`
- outer_sha256: `da317cd1c67395b9027127776fa794fd0cdc6f5eaa272d259cb8467e2231fc01`
- public_openapi_sha256: `a880f2fb866b230c39d4781048b87dc81f511360cbdc0104e2bd135d8878d2c5`
- sha256sums_sha256: `8bf1df43a9ba812934e031c6737d7634950cf361bff5b53d243e3aa6394f8685`
- source_commit: `536a02e8f600c1ee68696245f9133558601973f8`
- testkit_sha256: `91626babe41664d03a3eb6d5eca1f6a822406cc5267a48496b9dc2dc0acaeaf6`
- workflow_run_id: `46023659050`

Client and Testkit alpha.56, Public alpha.52 (101 operations), Admin and Webhook alpha.48. Site Schema references the prior alpha.23 bytes. All 35 predecessor records are preserved. The ledger records alpha.56 as the latest immutable release and clears its candidate. Storefront adoption uses the recorded exact Artifact. Metadata corrections require review and preserve immutable Artifact bytes.

## REL-057 Stripe checkout client alpha.57 reconciliation

PR #753 squash `8b0b1aa5b8fba7c0a14155ac34740eba6f1e22ce` and reviewed HEAD `5cf2b4255f893a226b2b2566cef4b50ed5dab82c` share tree `8877ace290e72868032d3f8cf85e0ea173d091b3`. Human confirmed that squash as publication Source. The five Required Checks passed on the merged Source. This change adds no migration. Operational migration applications and Runtime Activations are zero.

Canonical [publication and exact-ID readback](https://github.com/ideal-sol/oripa/actions/runs/46602558674), attempt 1. Independent readback verified the outer digest, five-file inventory, Manifest, SHA256SUMS and packed contracts.

- artifact_id: `15465140137`
- artifact_name: `oripa-storefront-contract-2.0.0-alpha.57`
- artifact_version: `2.0.0-alpha.57`
- client_sha256: `4ffe0e7691ade9a029df3626fd6e29315b61b9b4e09d11bf912c727fc79e080c`
- manifest_sha256: `cf1b5d0b60877b881e951baa4d88b160d63847af61acb6e60b23272a0190db00`
- outer_sha256: `883aa730bacfbe5b0905135a7a8fc38becdcb6b94e3912fd3e182016887c8366`
- public_openapi_sha256: `a880f2fb866b230c39d4781048b87dc81f511360cbdc0104e2bd135d8878d2c5`
- sha256sums_sha256: `121932bde71db733c6e36ebb4cb3b007f49a6d3f029bbc61feebeece41773948`
- source_commit: `8b0b1aa5b8fba7c0a14155ac34740eba6f1e22ce`
- testkit_sha256: `f9c867bfde978fba838d8a663874d441c8aab921e6079188f067c7dfab0e4d45`
- workflow_run_id: `46602558674`

Client and Testkit alpha.57, Public alpha.52 (101 operations), Admin and Webhook alpha.48. Site Schema references the prior alpha.23 bytes. All 36 predecessor records are preserved. The ledger records alpha.57 as the latest immutable release and clears its candidate. Storefront adoption uses the recorded exact Artifact. Metadata corrections require review and preserve immutable Artifact bytes.

## REL-058 Stripe Link Admin contract alpha.58 reconciliation

The package-only release from PR #755 uses source `305e96ab565aa61d6e36fffb6ad0cd870d726b20` and tree `7462a8eb746f8bbad7bce1fe507bdac85657ee86`. [Publication run 46910146712, attempt 1](https://github.com/ideal-sol/oripa/actions/runs/46910146712) published `oripa-storefront-contract-2.0.0-alpha.58`. Independent readback of Artifact ID `15621835745` verified the GitHub digest, Manifest, SHA256SUMS, Client, Testkit and Public OpenAPI checksums recorded in the [release ledger](../../../manifests/storefront-contract-releases.json).

The ledger appends alpha.58 after the original 37 entries and clears the pending candidate. Client and Testkit are alpha.58, Public is alpha.52 (101 operations), Admin is alpha.49, Webhook is alpha.48 and Site Schema references alpha.23. Storefront continues to use alpha.57.

## REL-059 LINE subject recovery contract alpha.59 reconciliation

The contract-additive release from PR #762 uses source `45539dd8e1f156d04a81560acdcc4d3d3fc9edb9` and tree `dfa7b5b88b669220d75a4a08e89bc7223d84b39c`. [Publication run 47308922243, attempt 1](https://github.com/ideal-sol/oripa/actions/runs/47308922243) published `oripa-storefront-contract-2.0.0-alpha.59`. Independent readback of Artifact ID `15827601978` verified the GitHub digest, Manifest, SHA256SUMS, Client, Testkit and Public OpenAPI checksums recorded in the [release ledger](../../../manifests/storefront-contract-releases.json).

The ledger appends alpha.59 after the original 38 entries and clears the pending candidate. Client and Testkit are alpha.59, Public is alpha.53 (101 operations), Admin is alpha.49, Webhook is alpha.48 and Site Schema references alpha.23. The Storefront adoption of alpha.59 is tracked separately.

## REL-060 LINE callback guidance contract alpha.60 reconciliation

The contract-additive release from PR #770 uses source `570f13cae4e57df4466a69af3842cee406ef6af6` and tree `03dc23b39a9d3f9cacd363ce4e4b8cf1aea07bf3`. [Publication run 48200965510, attempt 1](https://github.com/ideal-sol/oripa/actions/runs/48200965510) published `oripa-storefront-contract-2.0.0-alpha.60`. Independent readback of Artifact ID `16235794306` verified the GitHub digest, Manifest, SHA256SUMS, Client, Testkit and Public OpenAPI checksums recorded in the [release ledger](../../../manifests/storefront-contract-releases.json).

The ledger appends alpha.60 after the original 39 entries and clears the pending candidate. Client and Testkit are alpha.60, Public is alpha.54 (101 operations), Admin is alpha.49, Webhook is alpha.48 and Site Schema references alpha.23. Storefront adoption requires a separate change.

## REL-061 effect series and version-prize display corrections contract alpha.61 reconciliation

The contract-additive release from PR #782 uses source `19e5f282521944cd7d2ca6ad2bc02db4b286b65c` and tree `542630b1deaf4c8e8ff0fa4bfa56aec475b9d9b9`. [Publication run 49256709462, attempt 1](https://github.com/ideal-sol/oripa/actions/runs/49256709462) published `oripa-storefront-contract-2.0.0-alpha.61`. Independent readback of Artifact ID `16734958906` verified the GitHub digest, Manifest, SHA256SUMS, Client, Testkit and Public OpenAPI checksums recorded in the [release ledger](../../../manifests/storefront-contract-releases.json).

The ledger appends alpha.61 after the original 40 entries and clears the pending candidate. Client and Testkit are alpha.61, Public is alpha.55 (101 operations), Admin is alpha.50, Webhook is alpha.48 and Site Schema references alpha.23. Storefront adoption requires a separate change.

## REL-062 draw-time grade snapshots contract alpha.62 reconciliation

The contract-breaking release from PR #785 uses source `1f4672a833a59f9aac58a15ccd8ded942d557046` and tree `ec131fc8f3f255cb519cc77ea39b17058d9e1b60`. [Publication run 49288629407, attempt 1](https://github.com/ideal-sol/oripa/actions/runs/49288629407) published `oripa-storefront-contract-2.0.0-alpha.62`. Independent readback of Artifact ID `16752385417` verified the GitHub digest, Manifest, SHA256SUMS, Client, Testkit and Public OpenAPI checksums recorded in the [release ledger](../../../manifests/storefront-contract-releases.json).

The recorded grade stays fixed for the result while its prize name reflects the current correction. The ledger appends alpha.62 after the original 41 entries and clears the pending candidate. Client and Testkit are alpha.62, Public is alpha.56 (101 operations), Admin is alpha.50, Webhook is alpha.48 and Site Schema references alpha.23. Storefront adoption requires a separate change.

## REL-063 charge oripa purchase rights contract alpha.63 reconciliation

The contract-additive release from PR #780 uses source `7102daca526a3f2ce3bf23ccf16b90b0ddde0025` and tree `82fa25f9e08d0fd42be9ae8d792839c406203539`. [Publication run 49989171019, attempt 1](https://github.com/ideal-sol/oripa/actions/runs/49989171019) published `oripa-storefront-contract-2.0.0-alpha.63`. Independent readback of Artifact ID `17085837754` verified the GitHub digest, Manifest, SHA256SUMS, Client, Testkit and Public OpenAPI checksums recorded in the [release ledger](../../../manifests/storefront-contract-releases.json).

For Storefront adoption, handle `purchase_right_insufficient` and HTTP 409 `GACHA_PURCHASE_RIGHT_INSUFFICIENT`. Once the period ends, hide both the remaining draw count and the purchase prompt. The ledger appends alpha.63 after the original 42 entries and clears the pending candidate. Client and Testkit are alpha.63, Public is alpha.57 (101 operations), Admin is alpha.51, Webhook is alpha.48 and Site Schema references alpha.23. Storefront adoption requires a separate change.

## REL-064 game gacha contract alpha.64

[Source PR #809](https://github.com/ideal-sol/oripa/pull/809) includes the six game operations from #808 and four new reads. [Publication run 50605478260, attempt 1](https://github.com/ideal-sol/oripa/actions/runs/50605478260) published `oripa-storefront-contract-2.0.0-alpha.64` from `f3f2ee3c04f42dafaaacf5bd6cf6e893de0d1897`. Independent readback by Artifact ID `17357264450` verified all five files against the [release ledger](../../../manifests/storefront-contract-releases.json). Client and Testkit use alpha.64, Public alpha.58 has 111 operations, and Site Schema retains the alpha.23 reference.

Storefront adoption requires a separate change. On HTTP 422 `GAME_CURSOR_EXPIRED`, discard every cached page of the game list and request the first page with the same filters and no cursor. For `INVALID_GAME_INPUT`, correct the input.
