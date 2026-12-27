# infra — borde, redes, secretos, CI/CD y entorno de demostración (extra)

**Stack:** Caddy (`infra/edge`), Docker Compose v2 (`infra/compose`), GitHub Actions (`.github/`), entorno de demostración (extra) en VPS Ubuntu 24.04 (`infra/vps`).
**Nota:** la tesis se evalúa en local; el VPS es un extra de demostración (ADR-0014).
**Subagente:** `infra`. Explicación completa: `docs/arquitectura/repositorio-y-cicd.md`. Runbook: `docs/runbooks/despliegue-y-rollback.md`. Arranque de la demo en local: `infra/arranque-demo.md`.

## Mapa
| Ruta | Qué es |
|---|---|
| `infra/compose/docker-compose.yml` | Base: servicios, redes por zona y por par servicio–BD, secretos, `*-migrate` |
| `infra/compose/docker-compose.{prod,ci,dev,eval}.yml` | Overrides: prod (solo `pull`, salvo `bio-svc:<sha>`, que no se publica y se carga a mano), ci (build local, `bio-svc` en `runtime-ci`, `edge-proxy` solo en 127.0.0.1), dev (BD en 127.0.0.1), eval (imágenes `runtime` para medir; `make up-eval` / `make down-eval`) |
| `infra/edge/` | Caddyfile + imagen del `edge-proxy` |
| `infra/bundle/` | Imagen con los compose de un commit, que el VPS extrae |
| `infra/secrets/` | `generar.sh` y README; ningún secreto en git |
| `infra/vps/` | Entorno de demostración (extra): `bootstrap.sh`, `bin/{ssh-entrada,deploy,rollback,backup,restore}.sh`, `systemd/` |
| `.github/workflows/` | `ci` (PR), `pr-convenciones`, `cd` (main), `rollback`, `backmerge` |
| `.github/rulesets/` | Protección de `main` y `develop` como código (`scripts/aplicar_rulesets.sh`) |
| `.github/filters.yml`, `.github/unidades.json` | Carpeta → unidad; unidad → ruta y contexto de build |

## Reglas locales
- **Solo `edge-proxy` tiene `ports:`.** Docker publica saltándose `ufw`. Según ADR-0014, R5 rige en los compose base, ci y prod; la única excepción es `docker-compose.dev.yml`, que publica las bases solo en 127.0.0.1 para depurar y nunca se usa en una medición.
- `bio-svc` y `bio-db` solo en `net-bio` (con `auth-svc` y `bio-migrate`). Cada base solo comparte red con su servicio.
- Secretos como `secrets:` de Compose desde `${SECRETS_DIR}`; nunca en `environment:` (solo `*_FILE`). Directorio 700, archivos 644 (Compose sin Swarm no permite cambiar dueño ni modo).
- Contrato de BD igual en todos los servicios y sus `*-migrate`: `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD_FILE`.
- Cabeceras en el borde: HSTS, CSP (por defecto; `mf-admin` pone la suya con nonce), `nosniff`, `Referrer-Policy`, `Permissions-Policy: camera=(self)`, `frame-ancestors 'none'`. Cuerpo: 8 MB solo en `/bff/auth/face/*`, 1 MB el resto. `/internal/*` → 404.
- MFE estáticos con `handle_path` (el proxy quita el prefijo); `mf-admin` con `handle` (Next usa `basePath`).
- Imágenes con versión fijada, usuario no root, `read_only` y `cap_drop: [ALL]`.
- Acciones de GitHub en su versión mayor vigente; `cd.yml` compara contra la etiqueta `produccion`, no contra el commit anterior.
- La migración nunca la ejecuta la app al arrancar: la ejecuta `<svc>-migrate` antes del `up`. Solo hacia adelante, expand/contract.

## Comandos
```bash
export BIO_UMBRAL_TAU=<τ>       # obligatorio: sin él bio-svc no arranca (no se versiona)
make up                         # SOLO depuración: base + ci + dev, BD en 127.0.0.1 (genera secretos, build, migraciones, up)
make down                       # apaga lo de make up y borra sus datos
make up-eval                    # sistema de evaluación (ADR-0014): base + eval, imágenes runtime; aquí se mide
make down-eval                  # apaga la evaluación y conserva los datos
export REGISTRY=x TAG=x SECRETS_DIR=/tmp/s DOMINIO=localhost ACME_EMAIL=a@b.c
bash infra/secrets/generar.sh /tmp/s
docker compose -f infra/compose/docker-compose.yml -f infra/compose/docker-compose.prod.yml config --format json > /tmp/c.json
python3 scripts/ci_compose.py --verificar /tmp/c.json      # PLT-001, PLT-003, PLT-004, PLT-007
docker compose -f infra/compose/docker-compose.yml -f infra/compose/docker-compose.dev.yml config --format json > /tmp/d.json
python3 scripts/ci_compose.py --dev /tmp/d.json            # PLT-011: en dev solo las *-db publican, y en 127.0.0.1
actionlint && shellcheck infra/vps/bin/*.sh                 # si los tienes instalados
python3 scripts/ci_docs.py                                  # recuento de escenarios y términos en *.md
scripts/verificar_pr.sh <rama> <título> <cuerpo.md>         # antes de gh pr create
```
