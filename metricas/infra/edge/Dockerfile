FROM caddy:2.11.9-alpine
COPY Caddyfile /etc/caddy/Caddyfile
# API de administración de Caddy: solo escucha en loopback y no se publica.
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s CMD wget -qO /dev/null http://127.0.0.1:2019/config/ || exit 1
