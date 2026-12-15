#!/bin/sh
# Runs as the application UID inside a fresh network-isolated candidate.
set -eu
cd /tmp/preview/platform
case "$1" in
api)
    cd apps/api
    cmp composer.lock /var/www/backend/composer.lock
    cp -a /var/www/backend/vendor .
    mkdir -p storage/framework/cache/data storage/framework/sessions storage/framework/views storage/logs bootstrap/cache
    # The restricted role can only use preview auth and outbox tables.
    grep -q "'search_path' => 'public'" config/database.php
    sed -i "s/'search_path' => 'public'/'search_path' => 'oldfast,public'/" config/database.php
    php artisan package:discover
    exec php artisan serve --host=127.0.0.1 --port=8000
    ;;
admin|storefront)
    export CI=true
    if [ "${OLDFAST_VENDORED_CONTRACT:-0}" != 1 ]; then
        pnpm install --offline --frozen-lockfile --store-dir /opt/preview-store
    fi
    if [ "$1" = storefront ] && [ "${OLDFAST_VENDORED_CONTRACT:-0}" != 1 ]; then
        pnpm exec redocly bundle openapi/public/openapi.yaml --config openapi/redocly.yaml --output openapi/bundled/public.openapi.json
        pnpm storefront:generate
        pnpm testkit:generate
        pnpm site-schema:build
        pnpm storefront:build
        pnpm testkit:build
        cd /tmp/preview/site
        pnpm install --offline --frozen-lockfile --store-dir /opt/preview-store
        # Keep generated packages inside the site's Next.js project root.
        for pkg in storefront-client storefront-testkit site-schema; do
            package_dir=$(realpath "node_modules/@oripa/$pkg")
            rm -r "$package_dir/dist"
            cp -R "/tmp/preview/platform/packages/$pkg/dist" "$package_dir/"
            cp "/tmp/preview/platform/packages/$pkg/package.json" "$package_dir/"
        done
        cp -R /tmp/preview/platform/packages/site-schema/schema/. node_modules/@oripa/site-schema/schema/
    elif [ "$1" = storefront ]; then
        cd /tmp/preview/site
        pnpm install --offline --frozen-lockfile --store-dir /opt/preview-store
    else
        cd apps/admin
    fi
    if [ "$2" = build ]; then
        pnpm build
        exec pnpm start --hostname 127.0.0.1 --port 8000
    fi
    exec pnpm dev --hostname 127.0.0.1 --port 8000
    ;;
*) exit 2 ;;
esac
