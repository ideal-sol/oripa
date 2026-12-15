# OLD Test Fast Preview

OLDFAST-20261215 is the Human-approved addendum to Governance REV3 and Release Gates REV2 for pre-PR browser review. The infrastructure change itself requires Strict CI, fresh review, Human review and squash merge before host adoption. Use this path for application work after host acceptance. Record successful browser availability as `preview-ready`. Record formal Technical PASS only in the existing release process.

## One-time OLD Test setup

Retain the existing OLD Test services, database, ingress and canonical recovery. Confirm the host against the current OLD Test baseline record. Install rootless Podman from the OLD Test OS repository. Create a dedicated unprivileged `oldtest-fast` account with subordinate UID/GID ranges, a delegated cgroup v2 user service and limited disk quota for its **entire** container store. Bound the user slice's aggregate memory, swap and CPU to the OLD Test headroom. Give it read-only access to the two Git object databases and no privileged groups. Keep its home, registry authentication and containers configuration separate. Disable any implicit host mounts, secrets, environment injection and registry credentials. Use only local reviewed images with no secret-bearing layers. The application and build processes use UID 1000, no capabilities, no published ports, no host mounts and a loopback-only network namespace. Only the trusted relay mounts its candidate socket directory.

Install the reviewed command and adjacent start.sh under a root-owned directory. Run the command as the dedicated account with a clean login environment. Create /var/lib/oldtest-fast-preview as oldtest-fast with setgid and the Nginx group, mode 2750. Arrange nginx traverse access on candidate and route directories. The host configuration /etc/oldtest-fast-preview.json must be root-owned, regular, and read-only for the preview account. Set:

- environment to the literal OLD Test Fast Preview and machine_id to the verified OLD Test machine ID.
- platform_git and storefront_git to the local common Git directories (including .git).
- php to the local image ID of the approved OLD Test CLI runtime with /var/www/backend/composer.lock and vendor. Import that exact image into the dedicated rootless store. A composer.lock change requires a matching offline dependency seed.
- postgres to a pinned PostgreSQL 17 image ID with the postgres unprivileged account. Each API candidate initializes its own database and applies migrations and synthetic seed data. Only the matching API and trusted relay share its loopback namespace. Re-deploy API to recreate data. Rollback restores the retained API and its corresponding database.
- relay to a pinned local image ID containing socat. node is the local ID of the reusable seed below. All four IDs use sha256: followed by 64 hex characters.

Prepare the Node seed once from the two reviewed commits with seed-context.py PLATFORM_GIT PLATFORM_SHA SITE_GIT SITE_SHA NEW_CONTEXT. Build Node.Containerfile (copied into NEW_CONTEXT as Containerfile) with Podman and build argument NODE_IMAGE fixed to the approved Node 22.24.0 digest. Use an isolated builder with access only to the approved package registry. The dependency-only context contains workspace manifests, locks and vendored package tarballs. Its COW layers supply pnpm 10.12.1, native modules and the offline store. New dependency bytes require refreshing the seed before an offline candidate can consume them. Never populate a shared writable cache from an unreviewed candidate.

Before publishing either hostname, provision a dedicated DNS-01 origin certificate covering both names under the certificate name oldtest-fast-preview. Configure renewal using the existing OLD Test ACME mechanism. Provision preview-only Basic credentials interactively in /etc/nginx/oldtest-fast.htpasswd, readable by Nginx. Give the controller a dedicated probe identity in /etc/oldtest-fast-preview/probe.netrc, outside every container. Install the supplied nginx.conf as a separate include after checking certificate access and nginx -t. Reload Nginx gracefully. Resolve each name to the origin locally with curl --resolve, verifying TLS and the dedicated Basic challenge on the Storefront root and Admin login. Confirm both original OLD Test hosts retain their baseline responses. Configure CDN origin certificate validation and a cache bypass covering every path on both dedicated hosts. Publish the proxied fast-test and fast-admin records pointing at their respective OLD Test origins only after these checks. On first deployment, verify the anonymous, authenticated and anonymous sequence over public HTTPS and open both pages from desktop and mobile.

For reusable test accounts and catalog data, provision an optional PostgreSQL custom-format dump of the dedicated synthetic preview database at /etc/oldtest-fast-preview/synthetic-fixture.dump (root-owned, preview group, mode 0640). Never use a formal OLD Test or Production dump. Each new API restores that fixture into a new empty database before applying database/migrations-v2. Without a dump the controller builds a fresh V2 schema and a sample category. A paired feature commit may supply Database\\Seeders\\FastPreviewSeeder for feature-specific fixtures. The controller generates private, preview-only identity keys once so encrypted synthetic fixtures remain usable across candidates.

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

Open https://fast-test.luxe-pack.biz/ or https://fast-admin.luxe-pack.biz/login on desktop or mobile. The authenticated browser uses the same-origin API. The two hosts use the application's host-only realm cookies. Choose --storefront-page or --admin-page for a changed page that returns HTTP 200 with preview Basic auth. The HTTPS gate challenges anonymous requests, probes the selected page and verifies the active revision. Each successful receipt records preparation and total time in history.jsonl. Inspect authenticated application flows in a browser before opening the application PR.

### Repeated CSS edits

Use the same deploy command and page for each committed edit. With two distinct dev generations available, a single existing stylesheet change can reuse the parked Next.js server. The controller compares the complete Git diff with the parked commit and checks the emitted stylesheet bytes for the selected page. During recompilation the active host keeps serving its original generation. A verified change records `update: hot-css` and the emitted CSS digest. Multiple files, other code changes, incompatible Platform sources, or a page without a changed stylesheet use a fresh candidate. Source and route journals restore an interrupted switch. If a parked CSS generation cannot be restored in place, the controller reconstructs it from its original commit.

During initial host qualification, a second deployment of the reviewed UI baseline can prime a parked server before the first CSS edit. Measure memory headroom first. Status and history record which services have distinct current and previous candidates.

## Recovery and formal release

A failed build or local health check keeps traffic on the active generation. A failed HTTPS check restores the previous routing. Rollback switches the complete retained set, including its API database. The next invocation collects expired candidates under the deployment lock. For a controller or host restart, verify status and HTTPS, then redeploy the last recorded commits if the containers are unavailable. The canonical OLD Test ingress and database have no dependency on this controller.

Preview emits no OCI export, registry entry, release manifest, attestation or GitHub Artifact. After Human browser confirmation open the normal PR, run all five checks, fixed-head review and squash merge. The formal release builder obtains its own authority and artifacts. NEW Production requires separate Human approval.
