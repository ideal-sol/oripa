FROM php:8.4.28-cli-bookworm@sha256:85da896b3eeb8bcd83fe612e51a529b7d5983a1fab92ef5f63c7ac6e2842fc46 AS build

RUN php -r 'if (preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { throw new RuntimeException("Unsupported PHP ".PHP_VERSION); } echo "PHP ".PHP_VERSION.PHP_EOL;'

WORKDIR /var/www/backend

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        git \
        libpq-dev \
        libzip-dev \
        libjpeg62-turbo-dev \
        libpng-dev \
        ffmpeg \
        util-linux \
        unzip \
    && docker-php-ext-configure gd --with-jpeg \
    && docker-php-ext-install pdo_pgsql pcntl zip gd \
    && rm -rf /var/lib/apt/lists/*

COPY --from=composer:2@sha256:5946476338742b200bb9ff88f8be56275ddae4b3949c72305cb0dbf10cfcb760 /usr/bin/composer /usr/bin/composer
COPY apps/api/ ./

RUN php -r 'if (preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { throw new RuntimeException("Unsupported PHP ".PHP_VERSION); } echo "PHP ".PHP_VERSION.PHP_EOL;' \
    && composer install --no-interaction --prefer-dist --no-progress \
    && composer check-platform-reqs \
    && php -r 'if (preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { throw new RuntimeException("Unsupported PHP ".PHP_VERSION); } echo "PHP ".PHP_VERSION.PHP_EOL; require "vendor/autoload.php";'

FROM php:8.4.28-apache-bookworm@sha256:530fe79ff4c2737a4de714a7b1e6c741dbdb3dafcee0ce49a2b4993ca11ad7dd AS production-build

RUN php -r 'if (preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { throw new RuntimeException("Unsupported PHP ".PHP_VERSION); } echo "PHP ".PHP_VERSION.PHP_EOL;'

WORKDIR /var/www/backend

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        git \
        libpq-dev \
        libzip-dev \
        libjpeg62-turbo-dev \
        libpng-dev \
        ffmpeg \
        util-linux \
        unzip \
    && docker-php-ext-configure gd --with-jpeg \
    && docker-php-ext-install pdo_pgsql pcntl zip gd \
    && rm -rf /var/lib/apt/lists/*

COPY --from=composer:2@sha256:5946476338742b200bb9ff88f8be56275ddae4b3949c72305cb0dbf10cfcb760 /usr/bin/composer /usr/bin/composer
COPY apps/api/ ./

RUN php -r 'if (preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { throw new RuntimeException("Unsupported PHP ".PHP_VERSION); } echo "PHP ".PHP_VERSION.PHP_EOL;' \
    && composer install \
        --classmap-authoritative \
        --no-dev \
        --no-interaction \
        --no-progress \
        --prefer-dist \
    && composer check-platform-reqs --no-dev \
    && php -r 'if (preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { throw new RuntimeException("Unsupported PHP ".PHP_VERSION); } echo "PHP ".PHP_VERSION.PHP_EOL; require "vendor/autoload.php";'

FROM php:8.4.28-apache-bookworm@sha256:530fe79ff4c2737a4de714a7b1e6c741dbdb3dafcee0ce49a2b4993ca11ad7dd AS production

RUN php -r 'if (preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { throw new RuntimeException("Unsupported PHP ".PHP_VERSION); } echo "PHP ".PHP_VERSION.PHP_EOL;'

WORKDIR /var/www/backend

ARG OCI_VERSION
ARG OCI_REVISION
ARG OCI_CREATED
ARG OCI_SOURCE=https://github.com/ideal-sol/oripa

LABEL org.opencontainers.image.version="${OCI_VERSION}" \
      org.opencontainers.image.revision="${OCI_REVISION}" \
      org.opencontainers.image.source="${OCI_SOURCE}" \
      org.opencontainers.image.created="${OCI_CREATED}" \
      org.opencontainers.image.title="Oripa V2 API"

ENV APACHE_RUN_DIR=/tmp/apache2 \
    APACHE_LOCK_DIR=/tmp/apache2 \
    APACHE_LOG_DIR=/tmp/apache2

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        curl \
        apache2=2.4.72-1~deb12u1 \
        apache2-bin=2.4.72-1~deb12u1 \
        apache2-data=2.4.72-1~deb12u1 \
        apache2-utils=2.4.72-1~deb12u1 \
        libexpat1=2.5.0-1+deb12u6 \
        login=1:4.13.1+dfsg1-0+deb12u1 \
        passwd=1:4.13.1+dfsg1-0+deb12u1 \
        libc-bin=2.36-9+deb12u15 \
        libc-dev-bin=2.36-9+deb12u15 \
        libc6=2.36-9+deb12u15 \
        libc6-dev=2.36-9+deb12u15 \
        linux-libc-dev=6.1.195-1 \
        libzstd1=1.5.4+dfsg2-5+deb12u1 \
        zlib1g=1:1.2.13.dfsg-1+deb12u1 \
        libpam0g=1.5.2-6+deb12u3 \
        libpam-modules=1.5.2-6+deb12u3 \
        libpam-modules-bin=1.5.2-6+deb12u3 \
        libpam-runtime=1.5.2-6+deb12u3 \
        libpq5 \
        libzip4 \
        libjpeg62-turbo \
        libpng16-16 \
        libavformat59 \
        libavcodec59 \
        libavutil57 \
        libavdevice59 \
        libavfilter8 \
        libpostproc56 \
        libswresample4 \
        libswscale6 \
        util-linux \
    && test "$(dpkg-query -W -f='${Status} ${Version}' linux-libc-dev)" = 'install ok installed 6.1.195-1' \
    && test "$(dpkg-query -W -f='${Status} ${Version}' libexpat1)" = 'install ok installed 2.5.0-1+deb12u6' \
    && for package in login passwd; do \
        test "$(dpkg-query -W -f='${Status} ${Version}' "$package")" = 'install ok installed 1:4.13.1+dfsg1-0+deb12u1' || exit 1; \
    done \
    && for package in libpam0g libpam-modules libpam-modules-bin libpam-runtime; do \
        test "$(dpkg-query -W -f='${Status} ${Version}' "$package")" = 'install ok installed 1.5.2-6+deb12u3' || exit 1; \
    done \
    && rm -rf /var/lib/apt/lists/* \
    && a2enmod rewrite \
    && sed -ri 's/^Listen 80$/Listen 8000/' /etc/apache2/ports.conf

COPY --from=production-build /usr/local/lib/php/extensions/ /usr/local/lib/php/extensions/
COPY --from=production-build /usr/bin/ffprobe /usr/bin/ffprobe
COPY --from=production-build /usr/share/doc/ffmpeg/ /usr/share/doc/ffmpeg/
COPY --from=production-build /usr/local/etc/php/conf.d/ /usr/local/etc/php/conf.d/
COPY infra/docker/backend/uploads.ini /usr/local/etc/php/conf.d/uploads.ini
COPY infra/docker/backend/apache-production.conf /etc/apache2/sites-available/000-default.conf
COPY --from=production-build --chown=www-data:www-data /var/www/backend/ ./

RUN mkdir -p storage/app storage/framework/cache storage/framework/sessions storage/framework/views storage/logs bootstrap/cache /tmp/apache2 \
    && chown -R www-data:www-data storage bootstrap/cache /tmp/apache2

USER www-data

RUN php -r 'if (!extension_loaded("gd") || !function_exists("imagecreatefromjpeg")) { exit(1); }' \
    && /usr/bin/ffprobe -version >/dev/null \
    && /usr/bin/prlimit --version >/dev/null \
    && test ! -e /usr/bin/ffmpeg \
    && test ! -e /usr/bin/ffplay \
    && test ! -e /usr/bin/qt-faststart

RUN set -eu; \
    php -r 'if (preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { throw new RuntimeException("Unsupported PHP ".PHP_VERSION); } echo "PHP ".PHP_VERSION.PHP_EOL; require "vendor/autoload.php";'; \
    test ! -e public/.php-runtime-check.php; \
    printf '%s\n' '<?php if (PHP_SAPI !== "apache2handler" || preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { http_response_code(500); exit; } require __DIR__."/../vendor/autoload.php"; echo PHP_VERSION." ".PHP_SAPI;' > public/.php-runtime-check.php; \
    apache2-foreground & apache_pid=$!; \
    trap 'kill "$apache_pid" 2>/dev/null || true; wait "$apache_pid" 2>/dev/null || true; rm -f public/.php-runtime-check.php' EXIT; \
    response="$(curl --fail --silent --show-error --retry 10 --retry-connrefused --retry-delay 1 --max-time 5 http://127.0.0.1:8000/.php-runtime-check.php)"; \
    test "$response" = "$(php -r 'echo PHP_VERSION." apache2handler";')"; \
    printf '%s\n' "$response"

EXPOSE 8000

CMD ["apache2-foreground"]

FROM php:8.4.28-cli-bookworm@sha256:85da896b3eeb8bcd83fe612e51a529b7d5983a1fab92ef5f63c7ac6e2842fc46 AS preview

RUN php -r 'if (preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { throw new RuntimeException("Unsupported PHP ".PHP_VERSION); } echo "PHP ".PHP_VERSION.PHP_EOL;'

WORKDIR /var/www/backend

ARG OCI_VERSION
ARG OCI_REVISION
ARG OCI_CREATED
ARG OCI_SOURCE=https://github.com/ideal-sol/oripa

LABEL org.opencontainers.image.version="${OCI_VERSION}" \
      org.opencontainers.image.revision="${OCI_REVISION}" \
      org.opencontainers.image.source="${OCI_SOURCE}" \
      org.opencontainers.image.created="${OCI_CREATED}" \
      org.opencontainers.image.title="Oripa V2 API"

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bash \
        curl \
        login=1:4.13.1+dfsg1-0+deb12u1 \
        passwd=1:4.13.1+dfsg1-0+deb12u1 \
        libc-bin=2.36-9+deb12u15 \
        libc-dev-bin=2.36-9+deb12u15 \
        libc6=2.36-9+deb12u15 \
        libc6-dev=2.36-9+deb12u15 \
        linux-libc-dev=6.1.195-1 \
        libzstd1=1.5.4+dfsg2-5+deb12u1 \
        zlib1g=1:1.2.13.dfsg-1+deb12u1 \
        libpam0g=1.5.2-6+deb12u3 \
        libpam-modules=1.5.2-6+deb12u3 \
        libpam-modules-bin=1.5.2-6+deb12u3 \
        libpam-runtime=1.5.2-6+deb12u3 \
        libpq5 \
        libzip4 \
        libjpeg62-turbo \
        libpng16-16 \
        libavformat59 \
        libavcodec59 \
        libavutil57 \
        libavdevice59 \
        libavfilter8 \
        libpostproc56 \
        libswresample4 \
        libswscale6 \
        util-linux \
    && for package in login passwd; do \
        test "$(dpkg-query -W -f='${Status} ${Version}' "$package")" = 'install ok installed 1:4.13.1+dfsg1-0+deb12u1' || exit 1; \
    done \
    && for package in libpam0g libpam-modules libpam-modules-bin libpam-runtime; do \
        test "$(dpkg-query -W -f='${Status} ${Version}' "$package")" = 'install ok installed 1.5.2-6+deb12u3' || exit 1; \
    done \
    && rm -rf /var/lib/apt/lists/*

COPY --from=build /usr/local/lib/php/extensions/ /usr/local/lib/php/extensions/
COPY --from=build /usr/bin/ffprobe /usr/bin/ffprobe
COPY --from=build /usr/share/doc/ffmpeg/ /usr/share/doc/ffmpeg/
COPY --from=build /usr/local/etc/php/conf.d/ /usr/local/etc/php/conf.d/
COPY infra/docker/backend/uploads.ini /usr/local/etc/php/conf.d/uploads.ini
COPY --from=build /var/www/backend/ ./

RUN mkdir -p storage/app storage/framework/cache storage/framework/sessions storage/framework/views storage/logs bootstrap/cache \
    && chmod -R 775 storage bootstrap/cache

RUN php -r 'if (!extension_loaded("gd") || !function_exists("imagecreatefromjpeg")) { exit(1); }' \
    && /usr/bin/ffprobe -version >/dev/null \
    && /usr/bin/prlimit --version >/dev/null \
    && test ! -e /usr/bin/ffmpeg \
    && test ! -e /usr/bin/ffplay \
    && test ! -e /usr/bin/qt-faststart

RUN php -r 'if (preg_match("/^8[.]4[.][0-9]+$/D", PHP_VERSION) !== 1 || PHP_VERSION_ID !== 80428) { throw new RuntimeException("Unsupported PHP ".PHP_VERSION); } echo "PHP ".PHP_VERSION.PHP_EOL; require "vendor/autoload.php";'

EXPOSE 8000

CMD ["php", "artisan", "serve", "--host=0.0.0.0", "--port=8000"]
