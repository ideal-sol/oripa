# Build context contains manifest inputs from the reviewed seeds only (see runbook).
ARG NODE_IMAGE
FROM ${NODE_IMAGE}
USER root
RUN corepack enable && corepack prepare pnpm@10.12.1 --activate && test "$(node -v)" = v22.24.0
COPY --chown=1000:1000 platform /tmp/preview/platform
COPY --chown=1000:1000 site /tmp/preview/site
RUN mkdir -p /opt/preview-store && chown 1000:1000 /opt/preview-store /tmp/preview
USER 1000:1000
WORKDIR /tmp/preview/platform
RUN pnpm install --frozen-lockfile --ignore-scripts --store-dir /opt/preview-store
WORKDIR /tmp/preview/site
RUN pnpm install --frozen-lockfile --ignore-scripts --store-dir /opt/preview-store
# Keep the dependency store and native modules. Candidate snapshots own all source.
RUN find /tmp/preview -name node_modules -prune -o -type f -exec rm -- {} +
