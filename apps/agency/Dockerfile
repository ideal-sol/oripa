FROM node:22.24.0-alpine3.24@sha256:c61d3350ca158f233d0089b94230c2225bbad04cf25d7c7b9f7dd1a113ff8a75 AS build
WORKDIR /workspace
ENV NEXT_TELEMETRY_DISABLED=1
RUN corepack enable && corepack prepare pnpm@10.12.1 --activate
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/agency/package.json apps/agency/package.json
COPY apps/admin/package.json apps/admin/package.json
COPY packages/platform/package.json packages/platform/package.json
COPY packages/storefront-client/package.json packages/storefront-client/package.json
COPY packages/site-schema/package.json packages/site-schema/package.json
COPY packages/storefront-testkit/package.json packages/storefront-testkit/package.json
RUN pnpm install --frozen-lockfile
COPY apps/agency apps/agency
COPY apps/admin/src/app/globals.css apps/admin/src/app/globals.css
COPY apps/admin/src/components/shell/admin-page-header.tsx apps/admin/src/components/shell/admin-page-header.tsx
COPY apps/admin/src/components/agencies/agency-aggregate-table.tsx apps/admin/src/components/agencies/agency-aggregate-table.tsx
COPY apps/admin/src/lib/format/jpy.ts apps/admin/src/lib/format/jpy.ts
RUN pnpm --filter @oripa/agency build

FROM node:22.24.0-alpine3.24@sha256:c61d3350ca158f233d0089b94230c2225bbad04cf25d7c7b9f7dd1a113ff8a75 AS production

RUN case "$(apk --print-arch)" in \
        x86_64) busybox_version=1.37.0-r35 ;; \
        aarch64) busybox_version=1.37.0-r35 ;; \
        *) exit 1 ;; \
    esac && apk add --no-cache \
    busybox="$busybox_version" \
    busybox-binsh="$busybox_version" \
    ssl_client="$busybox_version" \
    libcrypto3=3.5.10-r0 \
    libssl3=3.5.10-r0
ARG OCI_VERSION
ARG OCI_REVISION
ARG OCI_CREATED
ARG OCI_SOURCE=https://github.com/ideal-sol/oripa
LABEL org.opencontainers.image.version="${OCI_VERSION}" \
      org.opencontainers.image.revision="${OCI_REVISION}" \
      org.opencontainers.image.source="${OCI_SOURCE}" \
      org.opencontainers.image.created="${OCI_CREATED}" \
      org.opencontainers.image.title="Oripa V2 Agency"
ENV HOSTNAME=0.0.0.0 NEXT_TELEMETRY_DISABLED=1 NODE_ENV=production PORT=3000
WORKDIR /app
COPY --from=build --chown=node:node /workspace/apps/agency/.next/standalone/ ./
COPY --from=build --chown=node:node /workspace/apps/agency/.next/static/ ./apps/agency/.next/static/
RUN rm -rf /usr/local/lib/node_modules/corepack /usr/local/lib/node_modules/npm \
    && rm -f /usr/local/bin/corepack /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/pnpm /usr/local/bin/pnpx
USER node
WORKDIR /app/apps/agency
EXPOSE 3000
CMD ["node", "server.js"]
