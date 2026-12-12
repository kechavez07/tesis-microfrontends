# biblioteca-svc — servicio GraphQL de biblioteca

**Stack:** PHP 8.3 + Laravel 13 + Lighthouse (GraphQL) + `web-token/jwt-framework` o `firebase/php-jwt` + PostgreSQL (`biblioteca-db`).
**Subagente:** `php-biblioteca`. **Contratos:** `contracts/graphql/biblioteca.graphql`, `contracts/token-interno/contrato.md` (`aud=biblioteca-svc`).
**Redes:** `net-app` (JWKS del bff) y `net-data-biblioteca`.

## Reglas locales
- Middleware propio que valida el token interno según el contrato (lista blanca ES256, `iss`, `aud`, `typ`, `exp`) con JWKS en caché; fallo cerrado. No usar guards de sesión de Laravel.
- Autorización por rol con policies y por propiedad (`prestamo.usuario_id = sub`).
- `APP_DEBUG=false`; sin rutas web ni Sanctum/Passport.
- Sistema de archivos de solo lectura en producción: logs a `stderr`, vistas compiladas en `/tmp/views`, caché y sesión en memoria (`array`). Nada escribe en `storage/` en tiempo de ejecución.
- Dos imágenes: `biblioteca-svc` (php-fpm, `Dockerfile`) y `biblioteca-web` (nginx, `Dockerfile.web`).

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DATABASE_URL=… t make ci`.

Ciclo TDD rápido (sin PHP en el equipo): `docker build --target test -t t . && docker run --rm t vendor/bin/phpunit --testsuite=Unit`. Las pruebas usan PHPUnit directo, no `php artisan test`.
La configuración de BD solo se lee en `app/Support/Config/DatabaseConfig.php`. No ejecutes `config:cache`: escribiría la contraseña en disco.

## Configuración de base de datos
Lee `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` y la contraseña de `DB_PASSWORD_FILE` (en el CI llegan también `DB_PASSWORD` y `DATABASE_URL`). Lo mismo para la app y para su migración (`<svc>-migrate`). Nunca un valor por defecto.

## Tests obligatorios
Los nueve casos de `contracts/token-interno/contrato.md` · IDOR en préstamos · solo `BIBLIOTECARIO` registra devoluciones.
