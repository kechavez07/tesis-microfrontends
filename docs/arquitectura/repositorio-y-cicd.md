# Repositorio, CI/CD, VPS y bases de datos

Cómo se organiza el monorepo `tesis-microfrontends` y cómo viaja un cambio desde una rama hasta el VPS.
Es coherente con las decisiones D1–D12 de `arquitectura_diagramas_tesis.md` y con la configuración SDD
(`CLAUDE.md`, `.claude/`, `openspec/`, `contracts/`, `tests/acceptance/`).

> **El VPS es el entorno de demostración (extra), fuera de la tesis** (ADR-0014). La tesis se evalúa en un equipo
> local con Docker Compose; ningún resultado se mide en el VPS. Los nombres técnicos `production`, `produccion` y
> `docker-compose.prod.yml` se conservan.

## 1. Estructura

```
tesis-microfrontends/
├── apps/                       Código que se ejecuta en el NAVEGADOR (zona Z0)
│   ├── shell/                  React + Vite · host, authFetch, BroadcastChannel
│   ├── mf-sso/                 React + MediaPipe (WASM local, SRI)
│   ├── mf-admin/               Next.js (Multi-Zones /admin, output standalone)
│   ├── mf-academico/           React
│   └── mf-biblioteca/          Angular + apollo-angular
├── services/                   Código que se ejecuta en el SERVIDOR (Z2/Z3)
│   ├── bff/                    NestJS · sesión, CSRF, tokens internos, JWKS, enrutador GraphQL por módulo
│   ├── auth-svc/               FastAPI · migrations/ (Alembic)
│   ├── bio-svc/                FastAPI + DeepFace · migrations/ (Alembic) · models/manifest.sha256
│   ├── admin-svc/              NestJS · migrations/ (node-pg-migrate)
│   ├── academico-svc/          Spring Boot · src/main/resources/db/migration (Flyway)
│   └── biblioteca-svc/         Laravel · database/migrations · Dockerfile.web (nginx)
├── packages/                   Código JS/TS compartido por los frontends (solo tipos y utilidades)
│   ├── shell-contract/         Tipos de window.__shell, eventos session:*, authFetch
│   ├── graphql-client/         Configuración común de Apollo (credentials, X-CSRF-Token, 401)
│   ├── eslint-config/
│   └── tsconfig/
├── contracts/                  Fuente de verdad entre equipos (ya existe)
│   ├── graphql/                SDL de cada servicio GraphQL de dominio
│   ├── pact/                   bff-*.json: los escribe node-backend con las pruebas de consumidor del BFF; los verifica cada servicio
│   └── token-interno/          contrato.md: claims, alg, aud por servicio (excepción bio-svc)
├── openspec/                   SDD: capacidades y escenarios (ya existe)
├── tests/
│   ├── acceptance/             Playwright, ATDD (ya existe)
│   ├── load/                   k6 · momento 2 de recolección (1…1000 VU)
│   └── security/               Pruebas de controles STRIDE · momento 3
├── infra/
│   ├── compose/                docker-compose.yml (base) + .prod / .ci / .dev
│   ├── edge/                   Caddyfile + Dockerfile del edge-proxy
│   ├── bundle/                 Imagen "paquete de despliegue" con los compose del commit
│   ├── secrets/                README + generar.sh (ningún secreto en git; dir 700, archivos 644)
│   └── vps/                    bootstrap.sh · bin/{ssh-entrada,deploy,rollback,backup,restore}.sh · systemd/
├── scripts/                    trazabilidad.py, configurar_github.sh (ya existen) + aplicar_rulesets.sh,
│                               ci_migraciones_sobre_base.sh
├── docs/{adr,arquitectura,runbooks}/
├── .github/
│   ├── workflows/              ci.yml · pr-convenciones.yml · cd.yml · rollback.yml · backmerge.yml
│   ├── rulesets/               develop.json · main.json (protección de ramas como código)
│   ├── filters.yml             carpeta → unidad (dorny/paths-filter)
│   ├── unidades.json           unidad → ruta
│   ├── CODEOWNERS · dependabot.yml
├── Makefile                    delega en el Makefile de cada unidad
└── .gitignore · .gitattributes · .editorconfig
```

**Por qué el BFF está en `services/` y no en `apps/`.** `apps/` es lo que corre en el navegador (Z0) y
`services/` lo que corre en el servidor. El BFF es servidor, tiene secretos y emite tokens. Además, los hooks
de ownership y los `CLAUDE.md` por carpeta ya usan `services/bff`.

**Por qué no Nx ni Turborepo.** Hay cinco lenguajes (TS, Python, Java, PHP y Angular con su propio CLI).
Nx y Turborepo brillan en monorepos JS; aquí añadirían una capa sin entender Maven, Composer ni pip.
Basta con `dorny/paths-filter` + un **contrato de Makefile** igual en todas las unidades.

### Contrato de cada unidad

Cada carpeta de `apps/*` y `services/*` tiene:

| Archivo | Obligatorio |
|---|---|
| `Makefile` | Objetivos `lint`, `test-unit`, `migrate`, `test-integration`, `test-contract`, `ci` |
| `Dockerfile` | Etapas `test` (toolchain + código, `CMD make ci`) y `runtime` (mínima, no root, `HEALTHCHECK`) |
| `CLAUDE.md` | Reglas locales del rol (ya existe) |
| `tests/unit`, `tests/integration`, `tests/contract` | Las dos últimas solo en servicios |

El CI construye la etapa `test` y ejecuta `make ci` **dentro** de la imagen. El runner no necesita
Node, Python, Java ni PHP, y `docker build --target test . && docker run … make ci` reproduce el CI en tu equipo.

## 2. Ramas y reglas

| Rama | Origen → destino | Fusión | Reglas (en `.github/rulesets/`) |
|---|---|---|---|
| `main` | solo desde `develop` o `hotfix/*` | **merge commit** | sin push directo ni force push; checks `ci-ok`, `titulo`, `origen`; **sin** "rama al día" (ver abajo); 0 aprobaciones por defecto |
| `develop` | desde ramas de tarea, o `main` (backmerge) | **squash** | sin push directo; checks verdes; rama al día (`strict`); conversaciones resueltas |
| `<tipo>/<área>/<issue>-<slug>` | de `origin/develop` → `develop` | — | se borra al fusionar |
| `hotfix/<área>/<issue>-<slug>` | de `main` → `main`, y luego a `develop` | — | `backmerge.yml` crea `chore/release/<pr>-backmerge` desde `main` y abre el PR a `develop` |

GitHub no puede limitar con reglas **desde qué rama** entra un PR. Por eso existe el check `origen` en
`pr-convenciones.yml`: falla si alguien abre `feat/... → main`.

**Ojo, autor único.** GitHub no deja aprobar un PR propio. Con "1 aprobación obligatoria" en `develop`
te bloquearías a ti mismo en cada tarea. Por eso:
- `develop`: 0 aprobaciones. La revisión la hacen los checks + el subagente `revisor-seguridad` + GGA.
- `main`: 0 aprobaciones por defecto. Cuando el tutor sea colaborador, sube a 1 en `.github/rulesets/main.json`,
  descomenta `CODEOWNERS` y vuelve a ejecutar `scripts/aplicar_rulesets.sh`. Si no va a revisar en GitHub, usa
  "Required reviewers" en el Environment `production`, que sí puedes aprobar tú.

**Por qué `main` no exige "rama al día" (`strict`).** Cada `develop → main` crea en `main` un merge commit que
`develop` nunca recibe. Con `strict`, el siguiente PR de release pediría actualizar `develop` con `main`, y eso es
un push a `develop`, que la regla prohíbe: quedarías bloqueado desde el segundo despliegue. En `develop` sí se exige,
porque las ramas de tarea se pueden actualizar. Por lo mismo, el backmerge usa una rama intermedia.

**Plan de GitHub.** Los rulesets y los revisores del Environment en repos **privados** requieren GitHub Pro/Team
(gratis con el GitHub Student Developer Pack). En un repo público funcionan con la cuenta gratuita.

**Por qué un solo check `ci-ok`.** Como los jobs se crean según lo que cambió, sus nombres varían.
La regla exige solo `ci-ok`, que falla si algún job necesario falló. Así no hay que tocar la regla al
añadir un servicio.

**Convención.** `hotfix` ya es tipo de **rama** en `CLAUDE.md`, en `session_context.py` y en el check `origen`.
El **título** del PR de hotfix sigue siendo `fix(<área>): …`. Las ramas `dependabot/*` están exentas de `origen` e `issue`.

## 3. CI en cada PR (`ci.yml`)

```
changes ──► unidad (matriz, solo lo que cambió) ──┐
        ├─► migraciones-sobre-base ───────────────┤
trazabilidad (siempre) ───────────────────────────┤
compose-valido (siempre) ─────────────────────────┼──► ci-ok   (check obligatorio)
aceptacion (solo PR → main) ──────────────────────┘
```

| Job | Qué comprueba |
|---|---|
| `unidad` | lint + formato, unit, **migraciones desde cero** contra Postgres real (`services:`), integración, contrato (Pact), y build del `runtime` (detecta un Dockerfile roto). Una unidad sin manifiesto (sin scaffold) se omite con aviso |
| `migraciones-sobre-base` | Aplica las migraciones de `develop`/`main` y **después** las del PR sobre la misma BD. Detecta la migración que funciona desde cero pero rompe una base con datos ya migrada |
| `trazabilidad` | `scripts/trazabilidad.py`: escenario de aceptación sin prueba o ID inexistente = fallo; hacia `main`, todo escenario cubierto |
| `compose-valido` | `docker compose config` + `scripts/ci_compose.py`: PLT-001 (solo `edge-proxy` publica), PLT-003 (redes internas, cada BD solo con su servicio), PLT-004 (`bio` aislado), PLT-007 (ningún secreto en `environment`) |
| `aceptacion` | Solo en `develop → main`: `trazabilidad.py --estricto` + sistema completo con `docker-compose.ci.yml` + Playwright |

**Contratos (Pact) con GraphQL.** El BFF es consumidor: sus tests generan `contracts/pact/bff-<svc>.json`.
`node-backend` escribe y commitea esos archivos `contracts/pact/bff-*.json`; el resto de `contracts/**`
(OpenAPI, SDL, token interno y cualquier otro pact) es solo del `arquitecto`. Cada servicio es
proveedor y verifica ese archivo en su `make test-contract`. `filters.yml` hace que un cambio en
`contracts/pact/bff-auth-svc*.json` dispare también a `auth-svc`. Para la tesis no hace falta
Pact Broker: los pacts viven en el repo y se revisan por PR.

**Lo compartido dispara a sus consumidores.** Un cambio en `packages/**` prueba los cinco frontends.
Un cambio en `contracts/token-interno/**` prueba todos los servicios.

**`packages/` y el contexto de build.** Hoy cada unidad se construye con su carpeta como contexto. El día que un
frontend importe algo de `packages/`, ese contexto ya no basta: usa workspaces de npm en la raíz, cambia su
`context` a `"."` en `.github/unidades.json` (CI y CD ya lo leen) y ajusta su `Dockerfile` para copiar
`packages/` y su carpeta.

## 4. CD a `main` (`cd.yml`)

```
push a main
  └─ changes (vs. etiqueta git `produccion`: último SHA desplegado con éxito)
       └─ build + push SOLO de lo cambiado → ghcr.io/<repo>/<img>:<sha>  (con SBOM y provenance)
            └─ etiquetar: lo NO cambiado se re-etiqueta :main → :<sha> (sin reconstruir)
                 + infra-bundle:<sha> (los compose de ese commit)
                 └─ deploy (Environment production) → ssh deploy@vps "deploy <sha>"
                      └─ promover: :main → :<sha>  (solo si el deploy pasó)
```

**Base de comparación: la etiqueta `produccion`.** `promover` mueve la etiqueta git `produccion` al SHA desplegado.
El siguiente `cd` compara contra ella, no contra el commit anterior: si un despliegue falla, o un push se queda
cancelado en la cola de `concurrency`, sus cambios se reconstruyen en el siguiente en lugar de perderse
(con "commit anterior", la imagen nueva nunca se construiría y se re-etiquetaría la vieja). El nombre del registro
se pasa a minúsculas (`ghcr.io` las exige).

**Por qué re-etiquetar.** Si solo construyes lo que cambió y despliegas con un `TAG` único, los servicios
no cambiados no tendrían imagen con ese SHA. `docker buildx imagetools create` copia la etiqueta en el
registry en segundos, sin reconstruir. Resultado: **un SHA describe el sistema completo**, y el rollback
consiste en volver a ejecutar el SHA anterior.

**Primer despliegue.** Aún no existen etiquetas `:main` ni la etiqueta `produccion`: `cd` construye todo solo.
Condición previa al primer despliegue del entorno de demostración (extra, ADR-0014): todas las unidades tienen al
menos un scaffold mínimo (aunque sea un "hola mundo" con `/health`), porque su compose las referencia a todas.

**Environment `production`** (Settings → Environments):

| Secreto | Valor |
|---|---|
| `VPS_HOST` | IP o dominio |
| `VPS_SSH_KEY` | clave privada ed25519 **dedicada** a despliegues |
| `VPS_KNOWN_HOSTS` | salida de `ssh-keyscan <host>` (nunca `StrictHostKeyChecking=no`) |

El token de GHCR **no** va aquí. El VPS hace `docker login` una sola vez con un token **clásico** de solo
`read:packages` (GHCR no admite tokens de grano fino).
Como protección opcional, activa "Required reviewers" y la rama permitida `main`.

**Versionado.** Las imágenes llevan el SHA. Para la versión semver basta con el título del PR
`chore(release): v0.1.0`, más una etiqueta git `v0.1.0` sobre el merge. Si después quieres changelog
automático, `release-please` funciona sobre `main` porque el merge commit conserva los commits squash de `develop`.

## 5. VPS

| Elemento | Decisión |
|---|---|
| SO | Ubuntu 24.04 LTS, `unattended-upgrades`, `fail2ban` |
| Acceso | SSH solo con clave, en `/etc/ssh/sshd_config.d/00-plataforma.conf` (en Ubuntu los `*.conf` de ese directorio ganan a `sshd_config`). `bootstrap.sh` se niega a seguir si ningún administrador tiene clave, para no dejarte fuera |
| Firewall | `ufw` 22/80/443. **Docker publica puertos saltándose ufw**, por eso solo `edge-proxy` publica |
| Usuario `deploy` | Su clave en `authorized_keys` lleva `command="…/ssh-entrada.sh"`: solo puede ejecutar `deploy <sha>`, `rollback` o `estado`. Si roban la clave del CI, no obtienen una shell |
| Directorios | `/opt/plataforma/{releases/<sha>, bin, secrets (700), backups}` · `plataforma.env` · `current.sha` · `previous.sha` |
| TLS | Caddy con ACME automático (Let's Encrypt). El dominio debe apuntar al VPS |

`deploy.sh` en orden: lock → extraer `infra-bundle:<sha>` → `pull` de todo (si falla, el entorno de demostración (extra) sigue intacto)
→ respaldo (omite las bases que aún no existen, como en el primer despliegue) → migraciones → `up -d --wait` → healthcheck HTTPS de extremo a extremo → si falla, rollback
automático → actualizar `current.sha`/`previous.sha` → conservar 5 releases → `prune`.

Preparación única: `sudo bash infra/vps/bootstrap.sh "<clave pública>"`, copiar `infra/vps/bin/*` a
`/opt/plataforma/bin`, crear `plataforma.env` desde el `.example`, `infra/secrets/generar.sh /opt/plataforma/secrets`,
activar `plataforma-backup.timer`.

## 6. Bases de datos

**Propiedad.** Una base por servicio (D12) y **una red Docker por par servicio–BD** (`net-data-auth`, …).
Así `admin-svc` no puede ni resolver el nombre `auth-db`. `bio-db` vive en `net-bio` junto a `bio-svc` y `auth-svc`.
`biblioteca-svc` (php-fpm) está también en `net-app`, porque es quien valida el token y necesita el JWKS del `bff`.
`bio-svc` no alcanza al `bff`: valida con la clave pública montada como secreto (`jwt_public_key`).

**Contrato de configuración** (igual en cada servicio y su `*-migrate`): `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`,
`DB_PASSWORD_FILE`. En el CI llegan además `DB_PASSWORD` y `DATABASE_URL`.

**Migraciones.**

| Servicio | Herramienta | Carpeta |
|---|---|---|
| auth-svc, bio-svc | Alembic | `migrations/versions/` |
| admin-svc | node-pg-migrate | `migrations/` |
| academico-svc | Flyway (`spring.flyway.enabled=false` en la app; perfil `migrate`) | `src/main/resources/db/migration/` |
| biblioteca-svc | Laravel | `database/migrations/` |
| bff (Redis) | — sin esquema; sesiones efímeras, sin persistencia | — |

Reglas:
1. **Solo hacia adelante.** No se ejecutan `down` en el entorno de demostración (extra); un error se corrige con otra migración.
2. **Expand / contract.** Cada migración tiene que funcionar con el código de la versión **anterior**, porque el
   rollback devuelve las imágenes pero no el esquema. Renombrar una columna = añadir la nueva + escribir en ambas
   (release N), migrar lecturas (N+1), borrar la vieja (N+2).
3. **La migración no la ejecuta la app al arrancar**: la ejecuta `<svc>-migrate`, la misma imagen con otro comando,
   antes del `up`. Así dos réplicas no compiten y un fallo detiene el despliegue antes de cambiar el código.
4. **El usuario de la app no tiene DDL** (D10). Pendiente de cablear: la primera migración de cada servicio crea un
   rol `<svc>_app` con solo DML, con su contraseña en un secreto propio (`<svc>_db_app_password`, añádelo a
   `generar.sh` y al compose), y el servicio se conecta con ese rol; `<svc>-migrate` sigue usando el propietario.
5. **Datos semilla** solo en `dev`/CI (`seeds/`), nunca en una migración.
6. Toda migración nueva pasa por `migraciones-sobre-base` en el PR.

**Respaldos.** `backup.sh` localiza cada base por las etiquetas de Compose (no necesita los archivos compose) y hace `pg_dump -Fc` de las cinco bases y cifra cada archivo con `age`. En el VPS
solo está la clave **pública**; la privada se guarda fuera (tu equipo + un gestor de contraseñas). Se ejecuta a diario
(timer systemd 03:17) y antes de cada despliegue. Retención: `BACKUP_RETENCION_DIAS` (14).
Copia fuera del VPS con `rclone` (recomendado). **Prueba de restauración** cada mes con `restore.sh` en una
instancia desechable: un respaldo que nunca se restauró no está probado.

**Biometría y LOPDP.** `bio-db` guarda plantillas ya cifradas con AES-GCM, y el respaldo añade una segunda capa
con `age`. Cuando un usuario revoca su consentimiento, su plantilla desaparece del entorno de demostración (extra) al momento y de los
respaldos en ≤ 14 días. Declara ese plazo en el texto de consentimiento y en la tesis.

## 7. Pendientes

- GraphQL sin supergrafo ya es la decisión (ADR-0011): el `bff` enruta a un endpoint por módulo y empaqueta los SDL de `contracts/graphql/`; el CI no cambia.
- Un PR creado con `GITHUB_TOKEN` (el backmerge) **no dispara workflows**. Pulsa "Update branch" en el PR (lo
  exige `develop` de todos modos) o ciérralo y ábrelo; o usa un token de GitHub App en `backmerge.yml`.
- **CSP de `mf-admin`:** Next.js inserta scripts en línea; necesita una CSP con nonce generada en su middleware. El
  proxy usa `?Content-Security-Policy` (solo si la respuesta no trae una), así que no la pisa.
- **Rol de base de datos sin DDL:** ver regla 4 de migraciones.
