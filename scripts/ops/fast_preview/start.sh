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
    preview_key() { php -r 'echo "base64:",base64_encode(random_bytes(32));'; }
    : "${APP_KEY:=$(preview_key)}" "${V2_AUDIT_HMAC_KEY:=$(preview_key)}"
    : "${V2_CONTACT_HMAC_KEY:=$(preview_key)}" "${V2_PII_CORRELATION_KEY:=$(preview_key)}"
    export APP_KEY V2_AUDIT_HMAC_KEY V2_CONTACT_HMAC_KEY V2_PII_CORRELATION_KEY
    php artisan package:discover
    php artisan migrate --force --path=database/migrations-v2
    if [ -f database/seeders/FastPreviewSeeder.php ]; then
        php artisan db:seed --force --class=FastPreviewSeeder
    else
        php <<'PHP'
<?php
$db = new PDO('pgsql:host=127.0.0.1;dbname=preview', 'preview');
$db->exec("INSERT INTO catalog_categories
    (public_id, code, slug, display_name, created_at, updated_at)
    VALUES (gen_random_uuid(), 'fast-preview', 'fast-preview', 'Fast Preview', now(), now())
    ON CONFLICT (code) DO NOTHING");
PHP
    fi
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
