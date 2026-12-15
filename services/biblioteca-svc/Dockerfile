# syntax=docker/dockerfile:1.7
FROM php:8.3.37-fpm-alpine3.24 AS base
WORKDIR /var/www
# libpq stays in the image; the headers are only needed to compile pdo_pgsql.
RUN apk add --no-cache libpq \
    && apk add --no-cache --virtual .build-deps $PHPIZE_DEPS postgresql-dev \
    && docker-php-ext-install pdo_pgsql opcache \
    && apk del .build-deps

FROM base AS deps
COPY --from=composer:2.11.3 /usr/bin/composer /usr/bin/composer
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-scripts --no-autoloader --prefer-dist --no-interaction

FROM deps AS test
RUN apk add --no-cache make && composer install --no-scripts --no-autoloader --no-interaction
COPY . .
RUN composer dump-autoload --no-scripts
ENV APP_ENV=testing
CMD ["make", "ci"]

FROM deps AS build
COPY artisan ./
COPY app app
COPY bin bin
COPY bootstrap bootstrap
COPY config config
COPY database database
COPY graphql graphql
COPY public public
# The file system is read-only at run time, so Laravel's manifests are written now.
# The database values are placeholders for this command only; nothing connects.
RUN composer dump-autoload --optimize --classmap-authoritative --no-scripts \
    && APP_ENV=testing DB_HOST=build DB_PORT=5432 DB_NAME=build DB_USER=build DB_PASSWORD=build \
       php artisan package:discover

FROM base AS runtime
# fcgi provides cgi-fcgi, which the healthcheck uses against the php-fpm ping.
RUN apk add --no-cache fcgi
COPY docker/php-fpm-ping.conf /usr/local/etc/php-fpm.d/zz-ping.conf
COPY docker/php-fpm-logs.conf /usr/local/etc/php-fpm.d/zz-logs.conf
COPY docker/php.ini /usr/local/etc/php/conf.d/zz-app.ini
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/biblioteca-entrypoint
COPY --from=build /var/www /var/www
ENV APP_ENV=production APP_DEBUG=false LOG_CHANNEL=stderr \
    CACHE_STORE=array SESSION_DRIVER=array VIEW_COMPILED_PATH=/tmp/views
USER www-data
# Fails closed (R12) before php-fpm listens; also runs before `php artisan migrate`.
ENTRYPOINT ["biblioteca-entrypoint"]
CMD ["php-fpm"]
HEALTHCHECK --interval=10s --timeout=3s CMD SCRIPT_NAME=/ping SCRIPT_FILENAME=/ping REQUEST_METHOD=GET cgi-fcgi -bind -connect 127.0.0.1:9000 | grep -q pong || exit 1
# nginx runs as its own service (biblioteca-web) and points at this php-fpm.
