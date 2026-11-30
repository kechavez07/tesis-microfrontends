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
COPY . .
RUN composer dump-autoload --optimize --classmap-authoritative && chown -R www-data storage bootstrap/cache
ENV APP_ENV=production APP_DEBUG=false
USER www-data
# nginx va como sidecar en compose (biblioteca-web) apuntando a este php-fpm
