#!/bin/sh
set -eu
php /var/www/bin/check-config.php
exec "$@"
