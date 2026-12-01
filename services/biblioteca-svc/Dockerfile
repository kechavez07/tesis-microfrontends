# syntax=docker/dockerfile:1.7
FROM php:8.3-fpm-alpine AS deps
WORKDIR /var/www
RUN apk add --no-cache postgresql-dev && docker-php-ext-install pdo_pgsql opcache
COPY --from=composer:2 /usr/bin/composer /usr/bin/composer
COPY composer.json composer.lock ./
RUN composer install --no-dev --no-scripts --prefer-dist

FROM deps AS test
RUN apk add --no-cache make && composer install --no-scripts
COPY . .
CMD ["make", "ci"]

FROM deps AS runtime
# fcgi aporta cgi-fcgi, que el healthcheck usa contra el ping de php-fpm
RUN apk add --no-cache fcgi
COPY docker/php-fpm-ping.conf /usr/local/etc/php-fpm.d/zz-ping.conf
COPY . .
RUN composer dump-autoload --optimize --classmap-authoritative && chown -R www-data storage bootstrap/cache
ENV APP_ENV=production APP_DEBUG=false
USER www-data
HEALTHCHECK CMD SCRIPT_NAME=/ping SCRIPT_FILENAME=/ping REQUEST_METHOD=GET cgi-fcgi -bind -connect 127.0.0.1:9000 | grep -q pong || exit 1
# nginx va como sidecar en compose (biblioteca-web) apuntando a este php-fpm
