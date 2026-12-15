# OLD Test Fast Preview

OLDFAST-20261215 is the Human-approved addendum to Governance REV3 and Release Gates REV2 for pre-PR browser review. The infrastructure change itself requires Strict CI, fresh review, Human review and squash merge before host adoption. Use this path for application work after host acceptance. Record successful browser availability as `preview-ready`. Record formal Technical PASS only in the existing release process.

## One-time OLD Test setup

Retain the existing OLD Test services, database, ingress and canonical recovery. Confirm the host against the current OLD Test baseline record. Install rootless Podman from the OLD Test OS repository. Create a dedicated unprivileged `oldtest-fast` account with subordinate UID/GID ranges, a delegated cgroup v2 user service and limited disk quota for its **entire** container store. Bound the user slice's aggregate memory, swap and CPU to the OLD Test headroom. Give it read-only access to the two Git object databases and no privileged groups. Keep its home, registry authentication and containers configuration separate. Disable any implicit host mounts, secrets, environment injection and registry credentials. Use only local reviewed images with no secret-bearing layers. The application and build processes use UID 1000, no capabilities, no published ports, no host mounts and a loopback-only network namespace. Only trusted relays mount the candidate and DB socket directories.

Install the reviewed command and adjacent start.sh under a root-owned directory. Run the command as the dedicated account with a clean login environment. Create /var/lib/oldtest-fast-preview as oldtest-fast with setgid and the Nginx group, mode 2750. Arrange nginx traverse access on candidate and route directories. The host configuration /etc/oldtest-fast-preview.json must be root-owned, regular, and read-only for the preview account. Set:

- environment to the literal OLD Test Fast Preview and machine_id to the verified OLD Test machine ID.
- platform_git and storefront_git to the local common Git directories (including .git).
- php to the local image ID of the approved OLD Test CLI runtime with /var/www/backend/composer.lock and vendor. Import that exact image into the dedicated rootless store. A composer.lock change requires a matching offline dependency seed.
- relay to the pinned socat image. node, php and relay are local immutable sha256 image IDs. Only the API network namespace has a DB relay.

Prepare the Node seed once from the two reviewed commits with seed-context.py PLATFORM_GIT PLATFORM_SHA SITE_GIT SITE_SHA NEW_CONTEXT. Build Node.Containerfile (copied into NEW_CONTEXT as Containerfile) with Podman and build argument NODE_IMAGE fixed to the approved Node 22.24.0 digest. Use an isolated builder with access only to the approved package registry. The dependency-only context contains workspace manifests, locks and vendored package tarballs. Its COW layers supply pnpm 10.12.1, native modules and the offline store. New dependency bytes require refreshing the seed before an offline candidate can consume them. Never populate a shared writable cache from an unreviewed candidate.

## Shared URLs and mode selection

Keep the existing DNS, TLS and HTTPS virtual hosts. Install nginx.conf in the http context and include nginx-server.conf inside each OLD Test TLS server. Check the effective config with nginx -t before a graceful reload. The browser locations on Formal must each return X-Oldtest-Mode formal and Cache-Control private, no-store (including static files). Use add_header with always in the locations themselves because several already set their own headers. Retain X-Robots-Tag. Strip Authorization and Proxy-Authorization before forwarding browser requests to applications. Preserve all original provider authentication headers, ingress guards, source and method controls in the existing webhook locations. Stripe, LINE including per-bot URLs, Paidy, Univapay, Fincode, payment returns and Google/LINE callbacks stay on Formal. Test provider flows while in formal mode. Keep both hostnames out of edge caches, including static files. Check actual cache rules and repeat identical anonymous and authenticated requests. Purge any pre-existing cached objects for these hosts on adoption.

Install oldtest-mode as a symlink to oldtest-fast-deploy. Both use the same preview account and lock. Pre-create the canonical deployment lock with read access for this account, retaining its inode and owner. Ensure the account can inspect the API health endpoint. Install a dedicated preview-only /etc/nginx/oldtest-fast.htpasswd and private /etc/oldtest-fast-preview/probe.netrc with entries for test.luxe-pack.biz and admin-test.luxe-pack.biz. Use separate browser and probe users. Retire credentials scoped to any prior hostnames before enrollment.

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

Ordinary iteration uses fast mode. Close old tabs and reload after switches. A trusted gateway marks requests from preview documents, filters request headers, maps only the matching realm's preview cookies, clears previous realm login cookies on HTML load and keeps Basic credentials out of application processes. Formal rejects stale marked requests. Preview rejects unmarked API calls and mutations. Do not enter live credentials. The same browser origin shares client storage. Use a clean test browser profile when switching trust contexts. The adapter expects Next HTML with a head element and the application's fetch/XHR transport.

## Shared OLD Test data

After adoption approval, check the OLD Test server and database identity, then provision database.sql once on that database. This creates the restricted oldfast_app role and a private schema for transient sessions, idempotency and undelivered events. Review grants with the actual schema at enrollment. Configure SCRAM for the login and allow only that login/database pair on the dedicated private socket relay. Pin /run/oldtest-fast-db/pg to that single OLD Test PostgreSQL endpoint using a supervised host-side PostgreSQL pooler or equivalent restricted Unix socket transport. Restrict its directory to the preview account. No host network or Docker socket goes to the application. Confirm access to the same catalog and account rows and denial of access to public session, outbox and provider write tables before enabling fast mode.

Provision the root-owned preview-group-readable 0640 /etc/oldtest-fast-preview/api.env with the shared DB_DATABASE, dedicated DB_PASSWORD and the OLD Test data keyring APP_KEY, V2_AUDIT_HMAC_KEY, V2_CONTACT_HMAC_KEY and V2_PII_CORRELATION_KEY. Match the active test data keys in both directions for encryption and lookup. Include APP_PREVIOUS_KEYS and V2_PII_CORRELATION_PREVIOUS_KEYS only when configured. Limit access to this test data to authorized development sources. Keep provider, GitHub, Basic, production and formal DB credentials outside the preview. Verify MFA and encrypted test records with synthetic accounts. The API uses private file cache and auth transactions, independent of formal Redis. No preview queue consumers or scheduler run. Formal workers continue to process their own queues, including in fast mode. Preview outbox rows remain private after a return to formal mode. Shared business edits persist and can affect formal scheduled tasks such as catalog publication.

Normal deployments do no schema work. Use the existing Migration Allocation Lock for reservations and creation. For a needed pre-merge change, verify compatibility with the running Formal source and workers, then bind its allocated filename and reviewed Git blob ID in the root-owned allocated_migrations map. Bind the administrator's local psql service oldtest_fast_ddl exclusively to this OLD Test database in /etc/oldtest-fast-preview/pg_service.conf. Run the trusted installed command as the operator, outside the application container.

```sh
oldtest-migrate --platform "$PLATFORM_SHA" "$MIGRATION_FILENAME"
```

Select the ordered suffix. The command takes the allocation, formal and preview locks and a transactional ledger lock. Only literal new tables or nullable columns of supported types are accepted. Complex changes require formal handling. Verify grants for newly introduced objects. Keep the allocation binding until formal reconciliation. The migration and exact Git blob receipt commit together. Formal validates recorded blobs and its existing ledger suffix skips applied entries. Data, schema and applied receipts survive both kinds of switch. Never run reset, seed, automatic down or restore on a switch.

For the fast CSS path, verify the Site's reviewed vendored artifact once. Set vendored_platform_source to its authoritative Platform source_commit and vendored_site_source to that verified Site commit. The controller compares the actual Git trees for contracts, packages, dependencies and vendored files. A match reuses the Site packages and skips Platform compilation. An absent binding or changed inputs triggers local contract generation from the selected Platform commit.

## Browser iteration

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

Open https://test.luxe-pack.biz/ or https://admin-test.luxe-pack.biz/login on desktop or mobile. The authenticated browser uses the same-origin API. The two hosts use the application's host-only realm cookies. Choose --storefront-page or --admin-page for a changed page that returns HTTP 200 with preview Basic auth. The HTTPS gate challenges anonymous requests, probes the selected page and verifies the active revision. Each successful receipt records preparation and total time in history.jsonl. Inspect authenticated application flows in a browser before opening the application PR.

### Repeated CSS edits

Use the same deploy command and page for each committed edit. With two distinct dev generations available, a single existing stylesheet change can reuse the parked Next.js server. The controller compares the complete Git diff with the parked commit and checks the emitted stylesheet bytes for the selected page. During recompilation the active host keeps serving its original generation. A verified change records `update: hot-css` and the emitted CSS digest. Multiple files, other code changes, incompatible Platform sources, or a page without a changed stylesheet use a fresh candidate. Source and route journals restore an interrupted switch. If a parked CSS generation cannot be restored in place, the controller reconstructs it from its original commit.

During initial host qualification, a second deployment of the reviewed UI baseline can prime a parked server before the first CSS edit. Measure memory headroom first. Status and history record which services have distinct current and previous candidates.

## Recovery and formal release

A failed build or local health check keeps traffic on the active generation. A failed HTTPS check restores the previous routing. Generation rollback switches the retained application set within fast mode. Shared data persists. The next invocation collects expired candidates under the deployment lock. For a controller or host restart, verify status and HTTPS, then redeploy the last recorded commits if the containers are unavailable. Before formal rollout verify formal mode, the existing ingress checks and ledger compatibility.

Preview emits no OCI export, registry entry, release manifest, attestation or GitHub Artifact. After Human browser confirmation open the normal PR, run all five checks, fixed-head review and squash merge. The formal release builder obtains its own authority and artifacts. NEW Production requires separate Human approval.
