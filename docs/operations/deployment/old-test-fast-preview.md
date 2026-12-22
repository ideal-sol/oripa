# OLD Test Fast Preview

> **Retired 2026-12-22. Historical reference only.** The Human decision
> ends `OLDFAST-20261215` and its pre-merge migration exception. No section
> below authorizes setup, mode changes, deployment, database work or recovery.
> Use [Ordinary feature deployment](old-test-deploy.md#ordinary-feature-deployment)
> for Formal and its authorized recovery path. Keep the old records and
> recovery conditions. This retirement makes no change to installed assets.

The former procedure recorded browser availability as `preview-ready`.
That result cannot establish Formal Technical PASS.

## One-time OLD Test setup

Retain the existing OLD Test services, database, ingress and canonical recovery. Confirm the host against the current OLD Test baseline record. Install rootless Podman from the OLD Test OS repository. Create a dedicated unprivileged `oldtest-fast` account with subordinate UID/GID ranges, a delegated cgroup v2 user service and limited disk quota for its **entire** container store. Bound the user slice's aggregate memory, swap and CPU to the OLD Test headroom. Give it read-only access to the two Git object databases and no privileged groups. Keep its home, registry authentication and containers configuration separate. Disable any implicit host mounts, secrets, environment injection and registry credentials. Use only local reviewed images with no secret-bearing layers. The application and build processes use UID 1000, no capabilities, no published ports, no host mounts and a loopback-only network namespace. Only trusted relays mount the candidate and DB socket directories.

Install the reviewed command and adjacent start.sh under a root-owned directory. Run the command as the dedicated account with a clean login environment. Create /var/lib/oldtest-fast-preview as oldtest-fast with setgid and the Nginx group, mode 2750. Arrange nginx traverse access on candidate and route directories. The host configuration /etc/oldtest-fast-preview.json must be root-owned, regular, and read-only for the preview account. Set:

- environment to the literal OLD Test Fast Preview and machine_id to the verified OLD Test machine ID.
- platform_git and storefront_git to the local common Git directories (including .git).
- php to the local image ID of the approved OLD Test CLI runtime with /var/www/backend/composer.lock and vendor. Import that exact image into the dedicated rootless store. A composer.lock change requires a matching offline dependency seed.
- relay to the pinned socat image. node, php and relay are local immutable sha256 image IDs. Only the API network namespace has a DB relay.

Prepare the Node seed once from the two reviewed commits with seed-context.py PLATFORM_GIT PLATFORM_SHA SITE_GIT SITE_SHA NEW_CONTEXT. Build Node.Containerfile (copied into NEW_CONTEXT as Containerfile) with Podman and build argument NODE_IMAGE fixed to the approved Node 22.24.0 digest. Use an isolated builder with access only to the approved package registry. The dependency-only context contains workspace manifests, locks and vendored package tarballs. Its COW layers supply pnpm 10.12.1, native modules and the offline store. New dependency bytes require refreshing the seed before an offline candidate can consume them. Never populate a shared writable cache from an unreviewed candidate.

## Shared URLs and mode selection

> Historical only. The mode commands below grant no switching authority.

Keep the existing DNS, TLS and HTTPS virtual hosts. Install nginx.conf in the http context and include nginx-server.conf inside each OLD Test TLS server. Check the effective config with nginx -t before a graceful reload. The browser locations on Formal must each return X-Oldtest-Mode formal and Cache-Control private, no-store (including static files). Use add_header with always in the locations themselves because several already set their own headers. Retain X-Robots-Tag. Strip Authorization and Proxy-Authorization before forwarding browser requests to applications. Preserve all original provider authentication headers, ingress guards, source and method controls in the existing webhook locations. Stripe, LINE including per-bot URLs, Paidy, Univapay, Fincode, payment returns and Google/LINE callbacks stay on Formal. Test provider flows while in formal mode. Keep both hostnames out of edge caches, including static files. Check actual cache rules and repeat identical anonymous and authenticated requests. Purge any pre-existing cached objects for these hosts on adoption.

Install oldtest-mode as a symlink to oldtest-fast-deploy. Both use the same preview account and lock. Pre-create the canonical deployment lock with read access for this account, retaining its inode and owner. Ensure the account can inspect the API health endpoint.

Use the existing OLD Test Storefront Basic credentials in both modes. Link the root-managed /etc/nginx/oldtest-storefront.htpasswd to the registered Formal Storefront password file. Verify that both resolve to the same file. Keep only the separate machine account in /etc/nginx/oldtest-fast.htpasswd and its private /etc/oldtest-fast-preview/probe.netrc entry for test.luxe-pack.biz. The probe header selects that account file and still requires valid Basic authentication. Retire the former Fast browser credentials. Never provide browser credentials to preview code.

Admin has no HTTP Basic challenge in either mode. Preserve application login, MFA, authorization and session isolation. Its login page, static resources and same-origin dev socket are reachable without a Basic password. Keep revision information off the Admin host.

Run the reviewed gateway as a supervised unprivileged Node 22 service, with a private runtime directory and umask 007. Give it read/traverse access to preview routes, and restrict socket access to Nginx. Start with a clean runtime directory on service restart.

```sh
node gateway.mjs /var/lib/oldtest-fast-preview /run/oldtest-fast-gateway/http
oldtest-mode status
oldtest-fast-deploy all --platform "$PLATFORM_SHA" --storefront "$SITE_SHA"
oldtest-mode fast
oldtest-mode formal
```

During formal mode, all stages a complete set on private sockets. The result is staged. Single-service changes and generation rollback require fast mode. One marker selects the entire browser surface. A failed switch restores the original mode. After an interruption, run status to reconcile the journal. Select formal for integration, formal deployment and recovery. Keep Formal services and workers running for callbacks. The formal Storefront requires Basic realm Restricted and Admin has its normal login without Basic. If Human temporarily disables Storefront Basic, restore it with Human authorization before the formal checks. Never substitute preview challenges for those checks.

For the return to Formal, the Storefront baseline is PR #312 at `a64cacbafec52790f322c557d8f21acc9090be14`. The controller requires HTTP 200 from the internal Storefront root and API health endpoint before changing modes and again after checking public HTTPS. A failed preflight keeps the current mode. A failed second check restores it even when Nginx returned the expected Basic challenge.

Ordinary iteration uses fast mode. Close old tabs and reload after switches. A trusted gateway marks requests from preview documents, filters request headers, maps only the matching realm's preview cookies, clears previous realm login cookies on HTML load and keeps Basic credentials out of application processes. Formal rejects stale marked requests. Preview requires the page marker for mutations and ordinary API calls. Do not enter live credentials. The same browser origin shares client storage. Use a clean test browser profile when switching trust contexts. The adapter expects Next HTML with a head element and the application's fetch/XHR transport.

Storefront image tags use Basic-protected GET or HEAD on the exact public content asset and catalog presentation content routes. The gateway sends no browser credentials to the public reader. Content reads try local Fast uploads first and fall back on 404. The registered Formal public API socket serves existing objects under its normal publication checks. Only raster image responses pass. Keep storage credentials and mounts out of Fast.

Adopt both Nginx includes and the gateway together under the OLD Test locks in formal mode. Refresh registered digests, validate Nginx and the gateway, then verify Formal before switching. The gateway checks the exact HTTPS origin and host for the Next HMR WebSocket and pins it to that host's active dev generation. Verify HTTP 101 and stable pages on both hosts. Build generations reject upgrades. Check both retained revisions before using `oldtest-fast-deploy rollback` in fast mode to select the previous application set. Use `oldtest-mode formal` for public recovery.

## Shared OLD Test data

After adoption approval, check the OLD Test server and database identity, then provision database.sql once on that database. This creates the restricted oldfast_app role and a private schema for transient sessions, idempotency and undelivered events. Review grants with the actual schema at enrollment. Configure SCRAM for the login and allow only that login/database pair on the dedicated private socket relay. Pin /run/oldtest-fast-db/pg to that single OLD Test PostgreSQL endpoint using a supervised host-side PostgreSQL pooler or equivalent restricted Unix socket transport. Restrict its directory to the preview account. No host network or Docker socket goes to the application. Confirm access to the same catalog and account rows and denial of access to public session, outbox and provider write tables before enabling fast mode.

Provision the root-owned preview-group-readable 0640 /etc/oldtest-fast-preview/api.env with the shared DB_DATABASE, dedicated DB_PASSWORD and the OLD Test data keyring APP_KEY, V2_AUDIT_HMAC_KEY, V2_CONTACT_HMAC_KEY and V2_PII_CORRELATION_KEY. Match the active test data keys in both directions for encryption and lookup. Include APP_PREVIOUS_KEYS and V2_PII_CORRELATION_PREVIOUS_KEYS only when configured. Limit access to this test data to authorized development sources. Keep provider, GitHub, Basic, production and formal DB credentials outside the preview. Verify MFA and encrypted test records with synthetic accounts. The API uses private file cache and auth transactions, independent of formal Redis. No preview queue consumers or scheduler run. Formal workers continue to process their own queues, including in fast mode. Preview outbox rows remain private after a return to formal mode. Shared business edits persist and can affect formal scheduled tasks such as catalog publication.

### Pre-merge migrations

> **Exception ended.** `OLDFAST-MIG-20261215` formerly allowed pre-merge
> migrations on the shared OLD Test database. Do not execute these steps.
> Retain past allocations and receipts for [Formal reconciliation](../../architecture/V2_RELEASE_GATES_FINAL_REV2_2026-08-30.md#old-test-formal-evidence).

#### One-time enrollment after merge

Install the reviewed operator command, migration_plan.py, plan_policy.py and render.php together in the protected controller directory. Provision its root-owned venv with pglast 7.25 (PostgreSQL 17 grammar) and psycopg2 2.9.10. These are operator tools only. Retain the old controller, mode command, application dependencies and network policy. Run database.sql only for initial preview setup. Run execution.sql once as the OLD Test database owner after provisioning the dedicated oldfast_ddl role. Existing preview installs only need execution.sql. Test on a disposable database before enrolling the shared one.

Use a dedicated, non-superuser DDL login with no database creation, role management, replication, external access roles, ownership of the database, or RLS bypass. Give it access only on the enrolled OLD server/database. Grant schema usage/create, required sequence usage and public.migrations ledger and lock rights. For ALTER and trigger work, use ownership through a narrowly scoped non-login table owner and retain Formal writer privileges. PostgreSQL requires ownership for ALTER. Never grant membership in a superuser role. Check actual ownership and grants first. Grant SELECT on approved reference tables and EXECUTE on pg_catalog.pg_control_system() for the cluster identity check. Keep the DDL credential unavailable to the preview account, relay and all containers.

Under the existing protected preview configuration directory install root-only 0600 ddl.dsn with exactly hostaddr, port, dbname, user, password. Use the existing private PostgreSQL endpoint. Set migration.json with database, address, cluster (string system identifier), formal (running API image revision), runtime_source (trusted PHP dependency seed commit) and reviewed (empty object initially). Refresh formal after an authorized Formal rollout. The operator independently checks the enrolled OLD host, protected registry, live API image, network and database addresses, cluster and login. Use a clean operator environment. Never log connection strings, query data or test secrets.

#### One review per change by the implementing operator

1. Follow the Migration Allocation Lock through reservation and handoff. Check current main, open PRs, other reservations and both OLD ledgers, including abandoned entries. Never recycle a consumed number. Keep the exact filename to Git blob map in allocated_migrations. Under the allocation lock record the binding after fixing the local commit. Finish the physical lock handoff before invoking the operator. Retain the logical reservation. Fetch main before planning. Include all missing prerequisites in filename order.
2. Run the trusted command with --plan. It sends just the selected blob to the reviewed Laravel renderer in a disposable unprivileged offline container, with no mounts, application boot, network or DB credentials. Review up() and the emitted SQL as untrusted data. Verify all operations correspond exactly. SQL with data-dependent PHP reads, application side effects, environment branches, runtime parameters or an incomplete simulation needs a deterministic equivalent or separate review. Prefer a set-based SQL backfill. Do not approve arbitrary renderer output.
3. Inspect the actual catalog, table size, lock cost, prior INSERT and UPDATE shapes, read paths and trigger behavior. Check Admin, Storefront, API, workers, scheduler, external callbacks, payments, SMS and LINE. Do not grant provider, dispatch, import worker or Formal session writes. The Fast side has no worker. Shared business edits can still affect Formal timers. Do not proceed if any side effect or old-writer compatibility remains uncertain.
4. Keep the plan outside the repository under root ownership. Add a review object to each step. Record specific old_writes, worker_provider_effects and recovery evidence as strings, tier and grant. The grant map defaults by operator choice to an empty object. Give only a newly created table read or write access where needed. Write means SELECT, INSERT, UPDATE and associated sequence usage. Review new columns on existing tables against inherited table grants. For B include rehearsal, max_rows (a bounded integer across DML in that step), and replacement_impact for an existing routine. Run --check, inspect the impact and store the returned registration by filename in the protected reviewed map. This binds the reviewed queries, scope, image, source and evidence. The operator performs this review without a separate Human checkpoint for A or compatible B.
5. Use --review on that same file. The locked command runs only bound SQL, never migration PHP with a privileged login. Reuse the registration for retries of the same plan. Then deploy only affected services. Contract pairing still applies. In Formal mode stage all privately. In Fast mode, for example, deploy just the API.

```sh
umask 077
oldtest-migrate --platform "$PLATFORM_SHA" --plan "$FILE1" "$FILE2" > "$PLAN"
# Review the SQL, add evidence and register the checked digests.
oldtest-migrate --platform "$PLATFORM_SHA" --check "$PLAN" "$FILE1" "$FILE2"
oldtest-migrate --platform "$PLATFORM_SHA" --review "$PLAN" "$FILE1" "$FILE2" &&
  oldtest-fast-deploy api --platform "$PLATFORM_SHA"
```

#### Classification and recovery

* A covers compatible additions such as a new independent table or a nullable column. Verify omitted columns and old reads. Escalate to B on material lock or data impact.
* B covers reviewed defaults, constraints, indexes, backfills, routine replacements and triggers affecting existing writers. Rehearse against representative isolated rows, including conflicts, old writes and application rollback. PostgreSQL parsing checks command types and nested mutations. It cannot prove business compatibility. Keep transactional SQL within the two-second lock and 30-second statement limits. Split large transformations into bounded forward steps. No concurrent index build or arbitrary dynamic PL/pgSQL runs here.
* C covers deletion, drops, truncation, incompatible writes, unknown behavior and lost recovery. Stop before execution, report affected data and dependent processes to Human and propose an additive transition or forward repair. Do not automate a down migration.

Allocation, deployment, preview, PostgreSQL advisory and ledger locks serialize application. A batch commits its SQL, grants, public migration names and private receipts together. Inspect oldfast.execution in ordinal order for source, SQL and review digests, affected rows, tier and time. Join oldfast.applied for the exact blob. Only committed successes persist. A failure rolls back the batch. On interruption recheck both ledgers before retrying the same plan, including when the commit acknowledgement was lost. A matching receipt skips execution. Restore a changed file's original bytes and allocate a forward correction.

Keep the receipt and logical allocation even if the PR closes. A postponed change may remain outside the next source. OLD Test verifies every prior Formal file, exact matching preview blobs where present and every actual ledger row. Only verified preview entries can be absent from source or bridge holes in application order. Unexplained rows, changed blobs and reused numbers fail closed. Ordinary pending files retain their order. Formal classification and writer checks remain mandatory. Production always has its own source order and ledger checks. A switch or generation rollback changes applications only. Never reset, reseed or roll back shared data.

### Contract pairing

For the fast CSS path, verify the Site's reviewed vendored artifact once. Set vendored_platform_source to its authoritative Platform source_commit and vendored_site_source to that verified Site commit. The controller compares the actual Git trees for contracts, packages, dependencies and vendored files. A match reuses the Site packages and skips Platform compilation. An absent binding or changed inputs triggers local contract generation from the selected Platform commit.

## Browser iteration

> Archived workflow. Do not start a new Preview session.

For an API or Storefront change, the controller compares the selected Platform commit with the active peer's recorded Platform commit under the deployment lock. Equal commits need no Git operation. Different commits need one path-limited Git diff of the public OpenAPI sources, shared components, bundle configuration and Storefront client inputs. A difference or unreadable revision requires `oldtest-fast-deploy api storefront --platform <platform-sha> --storefront <site-sha>`. Both candidates then use one Platform source and switch together after preparation. This conservative input check can also request a paired update for compatible contract edits. It does not test runtime conformance to the declared schema.

Commit the working changes in their dedicated local worktrees. Use the full commit from git rev-parse HEAD in each tree. These objects stay fixed even if either branch moves during the build. Uncommitted files are excluded. For example, with the two SHAs in PLATFORM_SHA and SITE_SHA:

```sh
oldtest-fast-deploy all --platform "$PLATFORM_SHA" --storefront "$SITE_SHA"
oldtest-fast-deploy storefront --platform "$PLATFORM_SHA" --storefront "$SITE_SHA"
oldtest-fast-deploy storefront --platform "$PLATFORM_SHA" --storefront "$SITE_SHA" --storefront-page /mypage
oldtest-fast-deploy api admin --platform "$PLATFORM_SHA"
oldtest-fast-deploy admin --mode build --platform "$PLATFORM_SHA"
oldtest-fast-deploy status
oldtest-fast-deploy rollback
```

The default dev mode compiles the selected Next.js page on demand. Subsequent CSS changes use a new local commit and the same command. Build mode runs the production-style application build inside the preview. A Storefront candidate bundles the selected Platform public OpenAPI source, generates Client and Testkit, then uses them privately. Production lockfiles, contract publication, migration allocation and the formal ledger follow their existing process.

Open https://test.luxe-pack.biz/ or https://admin-test.luxe-pack.biz/login on desktop or mobile. The browser uses the same-origin API and host-only realm cookies. Choose --storefront-page or --admin-page for a changed page that returns HTTP 200 under that host's policy. The HTTPS gate requires a Basic challenge before and after the Storefront or API probe and checks Admin without Basic. Check the complete active revision through the protected Storefront endpoint even for Admin-only changes. Each successful receipt records preparation and total time in history.jsonl. Inspect authenticated application flows in a browser before opening the application PR.

### Repeated CSS edits

Use the same deploy command and page for each committed edit. With two distinct dev generations available, a single existing stylesheet change can reuse the parked Next.js server. The controller compares the complete Git diff with the parked commit and checks the emitted stylesheet bytes for the selected page. During recompilation the active host keeps serving its original generation. A verified change records `update: hot-css` and the emitted CSS digest. Multiple files, other code changes, incompatible Platform sources, or a page without a changed stylesheet use a fresh candidate. Source and route journals restore an interrupted switch. If a parked CSS generation cannot be restored in place, the controller reconstructs it from its original commit.

During initial host qualification, a second deployment of the reviewed UI baseline can prime a parked server before the first CSS edit. Measure memory headroom first. Status and history record which services have distinct current and previous candidates.

## Recovery and formal release

> Historical recovery conditions only. Follow the [Formal runbook](old-test-deploy.md#ordinary-feature-deployment)
> for current recovery authority.

A failed build or local health check keeps traffic on the active generation. A failed HTTPS check restores the previous routing. Generation rollback switches the retained application set within fast mode. Shared data persists. The next invocation collects expired candidates under the deployment lock. For a controller or host restart, verify status and HTTPS, then redeploy the last recorded commits if the containers are unavailable. Before formal rollout verify formal mode, the existing ingress checks and ledger compatibility.

Preview emits no OCI export, registry entry, release manifest, attestation or GitHub Artifact. After Human browser confirmation open the normal PR, run all five checks, fixed-head review and squash merge. The formal release builder obtains its own authority and artifacts. NEW Production requires separate Human approval.
