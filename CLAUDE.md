# tesis-microfrontends

Plataforma universitaria con microfrontends heterogéneos y SSO de dos factores (contraseña + rostro, alternativa TOTP). Trabajo de integración curricular.

- Arquitectura (10 diagramas, decisiones D1–D12): `docs/arquitectura/arquitectura_diagramas_tesis.md`. Léela por secciones, no entera.
- Comportamiento acordado: `openspec/specs/` (170 escenarios con ID). Cambios en curso: `openspec/changes/`.
- Contratos entre piezas: `contracts/`. Decisiones: `docs/adr/`.
- Repositorio, CI/CD, entorno de demostración (extra) y bases de datos: `docs/arquitectura/repositorio-y-cicd.md`. La tesis se evalúa en local; el VPS es un extra fuera de la tesis (ADR-0014).

## Mapa del repo y roles

| Carpeta | Qué es | Stack | Rol dueño |
|---|---|---|---|
| `apps/shell` | Host, `authFetch`, cliente GraphQL, `BroadcastChannel` | React + Vite | `frontend-react` |
| `apps/mf-sso` | Login, TOTP, consentimiento, captura facial | React + MediaPipe | `frontend-react` |
| `apps/mf-admin` | Usuarios, roles, sesiones, reenrolamiento | Next.js (Multi-Zones) | `frontend-react` |
| `apps/mf-academico` | Cursos, matrículas, calificaciones | React | `frontend-react` |
| `apps/mf-biblioteca` | Catálogo, préstamos, reservas | Angular | `frontend-angular` |
| `services/bff` | Sesión, CSRF, tokens internos, JWKS, enrutador GraphQL por módulo (`/graphql/<módulo>`) | NestJS | `node-backend` |
| `services/admin-svc` | Servicio GraphQL de administración | NestJS | `node-backend` |
| `services/auth-svc` | Identidad, Argon2id, TOTP, bloqueos, consentimiento | FastAPI | `auth-python` |
| `services/bio-svc` | Retos, PAD, embeddings, plantillas cifradas | FastAPI + DeepFace + Silent-Face | `biometria` |
| `services/academico-svc` | Servicio GraphQL académico | Spring Boot | `java-academico` |
| `services/biblioteca-svc` | Servicio GraphQL de biblioteca | Laravel + Lighthouse | `php-biblioteca` |
| `packages/` | Tipos y utilidades JS/TS compartidos por los frontends | TypeScript | `frontend-react` |
| `infra/`, `.github/`, `Makefile` | Compose, borde, entorno de demostración (extra), secretos, CI/CD, rulesets | Caddy, Compose, Actions | `infra` |
| `tests/` | Aceptación (ATDD), carga, seguridad | Playwright, k6 | `qa-aceptacion` |
| `openspec/`, `contracts/`, `docs/adr/` | Especificaciones, contratos, decisiones | Markdown, OpenAPI, SDL | `arquitecto` |
| `docs/` | Documentación y evidencias | Markdown | `documentador` |

Coordinación (sesión de `develop`): `coordinador`. Revisión: `revisor-seguridad` (solo lectura).
Cada carpeta tiene su `CLAUDE.md`; un hook impide que un rol escriba fuera de su zona.
Terminología (ADR-0011): «servicio GraphQL de dominio» (`admin-svc`, `academico-svc`, `biblioteca-svc`) sustituye a «subgrafo»; no hay supergrafo ni gateway de composición.
Cada unidad de `apps/*` y `services/*` cumple el mismo contrato: `Makefile` (`lint`, `test-unit`, `migrate`, `test-integration`, `test-contract`, `ci`) y `Dockerfile` con etapas `test` y `runtime`.

## Cómo se trabaja

1. **Especificar (SDD).** Toda funcionalidad empieza como un cambio en `openspec/changes/<cambio>/` hecho por `arquitecto` y fusionado por PR. Sin escenario con ID, no hay código.
2. **Aceptación primero (ATDD).** `qa-aceptacion` deja una prueba pendiente por cada escenario de nivel `aceptacion`.
3. **TDD.** Cada tarea es un issue → una rama `<tipo>/<área>/<issue>-<slug>` desde `origin/develop` → un worktree de Orca con `claude --agent <rol>`. Prueba que falla, código mínimo, triangular, refactorizar.
4. **PR a `develop`** (squash). CI prueba solo las unidades afectadas dentro de su imagen, las migraciones y la trazabilidad; `pr-convenciones` valida título, rama e issue. `revisor-seguridad` revisa. Merge solo con `ci-ok` en verde.
5. **Despliegue.** PR `develop → main` (merge commit) → `cd.yml` construye, publica en GHCR por SHA y despliega en el entorno de demostración (extra, un VPS), que queda fuera de la tesis (ADR-0014). Urgencias: `hotfix/<área>/<issue>-<slug>` desde `main` → PR a `main` → `backmerge.yml` abre el PR de vuelta a `develop`.

Ramas: `<tipo>/<área>/<issue>-<slug>` con tipo `feat|fix|test|refactor|docs|chore|spec|ci|perf`, o `hotfix/<área>/<issue>-<slug>` desde `main`.
Commits y títulos de PR convencionales con alcance obligatorio: `feat(bff): emite token interno por aud` + `Refs #12`. Nunca `--no-verify`: GGA revisa cada commit. Nunca commits en `develop` ni en `main`.

### Convenciones para las métricas (todos los roles)

Los hooks `.claude/hooks/metricas_{sesion,issues,reparto}.py` abren y cierran solos una sesión de `speckit-metricas` por worktree y toman tokens, costo, modelo, rol, fase y horas del registro de Claude Code. Nadie ejecuta `sesion.ps1` a mano. Para que midan bien:

- **Título del PR con el número del issue como ámbito:** `feat(233): …`, `fix(204): …`. Así las líneas de código se asignan a su funcionalidad; si no, todo cuenta como `000-proyecto`. Debe seguir pasando `pr-convenciones`.
- **Trailer de causa.** Los commits que eliminan o reescriben código de producción llevan en el cuerpo `Causa: requisito`, `Causa: defecto` o `Causa: refactor`.
- **Todo con commit antes de cerrar la sesión del agente.** Las líneas sin commit no se miden.
- **Archivos de solo lectura para todos:** `.claude/hooks/metricas_*.py`, `metricas/tarifas-modelos.json`, `metricas/factores-cocomo.csv` y `metricas/sesiones/*.csv`. Nadie los edita a mano.

**Secuencia de fusión (coordinador).** `/exit` del agente → en su worktree: `git add metricas/sesiones && git commit -m "chore(<n>): registra la sesión de métricas" && git push` → `gh pr checks <N> --watch` → `gh pr merge <N> --squash --delete-branch` → `git pull --ff-only` en `develop`.

**Antes de cada toma de datos (desde `develop`).** `python3 .claude/hooks/metricas_issues.py sincronizar`, luego `recolectar.ps1`, y subir `specs/` y `metricas/sesiones/` en un PR `chore(metricas)`.

## Reglas que no se rompen (R1–R15)

Cada regla indica entre paréntesis su origen: una decisión D1–D12 de `docs/arquitectura/arquitectura_diagramas_tesis.md`, un ADR o un hallazgo de LoginSWS. Cítalas siempre como «R*n*».

- **R1 (D1).** **Ningún token en el navegador.** Solo la cookie opaca `__Host-sid` (o `__Host-presid`) con `HttpOnly; Secure; SameSite=Strict; Path=/`.
- **R2 (D2).** **Mismo origen**: `/`, `/sso`, `/admin`, `/academico`, `/biblioteca`, `/mf/{academico,biblioteca}/`, `/bff/*`, `/graphql/{admin,academico,biblioteca}`. Sin CORS con credenciales.
- **R3 (D3).** **Los MFE solo llaman a través del contrato del shell** (`contracts/shell-api.md`).
- **R4 (D5).** **Tokens internos por servicio** (`contracts/token-interno/contrato.md`): ES256, `typ=at+jwt`, `aud` único, ≤ 300 s; cada backend valida todo y autoriza por rol y propiedad. Fallo cerrado.
- **R5 (D6).** **Solo `edge-proxy` publica puertos.** Rige en los compose base, ci y prod. La única excepción es `docker-compose.dev.yml`, que publica las bases solo en `127.0.0.1` para depurar y nunca se usa en una medición (ADR-0014).
- **R6 (D7, D8; ADR-0011).** **`/graphql/<módulo>` es el único camino de datos de negocio**: un endpoint por módulo, sin supergrafo ni federación; el `bff` valida cada operación contra `contracts/graphql/<módulo>.graphql` antes de reenviarla, y cada MFE usa solo el endpoint de su módulo. La imagen facial va por `multipart` a `/bff/auth/face/*`.
- **R7 (D9).** **El segundo factor se decide en el servidor.** MediaPipe solo guía.
- **R8 (D10).** **Biometría:** solo embeddings cifrados AES-256-GCM. Ninguna imagen facial en disco, logs, repo ni fixtures. Consentimiento LOPDP.
- **R9 (D11).** **Bloqueos:** 5 fallos faciales → 30 s; 50 acumulados → solo TOTP + reenrolamiento.
- **R10 (D12).** **Base de datos por servicio.** Relaciones entre bases solo por UUID lógico.
- **R11 (D12).** **Logs** con `correlation_id`; nunca contraseñas, cookies, tokens, TOTP, nonces, imágenes ni embeddings.
- **R12 (D6; LoginSWS #5).** **Secretos** solo como Docker secrets (`infra/secrets/generar.sh`); el servicio no arranca si falta uno.
- **R13 (D12; ADR-0010).** **Migraciones** solo hacia adelante y compatibles con la versión anterior (expand/contract); las ejecuta `<svc>-migrate`, nunca la app al arrancar.
- **R14 (LoginSWS #13, #14).** **Errores al cliente genéricos** (sin enumeración, sin `str(e)`).
- **R15 (D7; LoginSWS #16).** **Sin CDN**: versiones fijadas, activos locales con SRI. Sin Swagger ni introspección en producción.

Si una tarea parece exigir romper una regla, detente y pregunta al coordinador.

## Memoria: qué se comparte y qué no

- **Compartido entre todos los agentes, solo porque la arquitectura lo exige**, y siempre por git y PR: este archivo, los `CLAUDE.md` de carpeta, `openspec/`, `contracts/`, `docs/adr/`.
- **Memoria de cada rol**: `.claude/rules/aprendizajes/<rol>.md`. Solo se carga al trabajar en la zona de ese rol y se revisa en el PR.
- **Desactivado**: la memoria automática de Claude Code en este proyecto (`autoMemoryEnabled: false`), porque sería una sola para todos los worktrees. Los roles no tienen acceso a Engram ni a otros MCP. El coordinador puede usar Engram solo para notas personales.
- Nada que otro agente necesite saber vive solo en una memoria: si importa, va a un archivo versionado.

## Pendientes que condicionan el diseño
No implementes un plan B sin ADR. Ya decididos: carga de remotos y Next.js (S2), resuelto por ADR-0015: Académico y Biblioteca son custom elements que el shell carga desde `/mf/<nombre>/` con manifiesto y SRI, y SSO y Administración van por ruta (Administración como zona de Next.js, Multi-Zones); GraphQL sin supergrafo, un endpoint por módulo (ADR-0011); identidad entre `auth-svc` y `bff` por aserción firmada propia con clave en Docker secrets, OIDC como trabajo futuro (ADR-0012); sin plan B en la nube para la detección de vida, con τ calibrado (ADR-0013); la tesis se evalúa en local y el VPS con CD desde `main` es un extra fuera de la tesis (ADR-0014).
