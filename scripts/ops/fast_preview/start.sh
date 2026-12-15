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
    export APP_KEY="base64:$(php -r 'echo base64_encode(random_bytes(32));')"
    php artisan package:discover
    php artisan migrate --force --seed
    exec php artisan serve --host=127.0.0.1 --port=8000
    ;;
admin|storefront)
    pnpm install --offline --frozen-lockfile --store-dir /opt/preview-store
    if [ "$1" = storefront ]; then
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
