# tesis-microfrontends

Plataforma universitaria con microfrontends heterogéneos y SSO de dos factores (contraseña + rostro, alternativa TOTP). Trabajo de integración curricular.

- Arquitectura (10 diagramas, decisiones D1–D12): `docs/arquitectura/arquitectura_diagramas_tesis.md`. Léela por secciones, no entera.
- Comportamiento acordado: `openspec/specs/` (66 escenarios con ID). Cambios en curso: `openspec/changes/`.
- Contratos entre piezas: `contracts/`. Decisiones: `docs/adr/`.
- Repositorio, CI/CD, VPS y bases de datos: `docs/arquitectura/repositorio-y-cicd.md`.

## Mapa del repo y roles

| Carpeta | Qué es | Stack | Rol dueño |
|---|---|---|---|
| `apps/shell` | Host, `authFetch`, cliente GraphQL, `BroadcastChannel` | React + Vite | `frontend-react` |
| `apps/mf-sso` | Login, TOTP, consentimiento, captura facial | React + MediaPipe | `frontend-react` |
| `apps/mf-admin` | Usuarios, roles, sesiones, reenrolamiento | Next.js (Multi-Zones) | `frontend-react` |
| `apps/mf-academico` | Cursos, matrículas, calificaciones | React | `frontend-react` |
| `apps/mf-biblioteca` | Catálogo, préstamos, reservas | Angular | `frontend-angular` |
| `services/bff` | Sesión, CSRF, tokens internos, JWKS, gateway | NestJS + Hive Gateway | `node-backend` |
| `services/admin-svc` | Subgrafo de administración | NestJS | `node-backend` |
| `services/auth-svc` | Identidad, Argon2id, TOTP, bloqueos, consentimiento | FastAPI | `auth-python` |
| `services/bio-svc` | Retos, PAD, embeddings, plantillas cifradas | FastAPI + DeepFace + Silent-Face | `biometria` |
| `services/academico-svc` | Subgrafo académico | Spring Boot | `java-academico` |
| `services/biblioteca-svc` | Subgrafo de biblioteca | Laravel + Lighthouse | `php-biblioteca` |
| `packages/` | Tipos y utilidades JS/TS compartidos por los frontends | TypeScript | `frontend-react` |
| `infra/`, `.github/`, `Makefile` | Compose, borde, VPS, secretos, CI/CD, rulesets | Caddy, Compose, Actions | `infra` |
| `tests/` | Aceptación (ATDD), carga, seguridad | Playwright, k6 | `qa-aceptacion` |
| `openspec/`, `contracts/`, `docs/adr/` | Especificaciones, contratos, decisiones | Markdown, OpenAPI, SDL | `arquitecto` |
| `docs/` | Documentación y evidencias | Markdown | `documentador` |

Coordinación (sesión de `develop`): `coordinador`. Revisión: `revisor-seguridad` (solo lectura).
Cada carpeta tiene su `CLAUDE.md`; un hook impide que un rol escriba fuera de su zona.
Cada unidad de `apps/*` y `services/*` cumple el mismo contrato: `Makefile` (`lint`, `test-unit`, `migrate`, `test-integration`, `test-contract`, `ci`) y `Dockerfile` con etapas `test` y `runtime`.

## Cómo se trabaja

1. **Especificar (SDD).** Toda funcionalidad empieza como un cambio en `openspec/changes/<cambio>/` hecho por `arquitecto` y fusionado por PR. Sin escenario con ID, no hay código.
2. **Aceptación primero (ATDD).** `qa-aceptacion` deja una prueba pendiente por cada escenario de nivel `aceptacion`.
3. **TDD.** Cada tarea es un issue → una rama `<tipo>/<área>/<issue>-<slug>` desde `origin/develop` → un worktree de Orca con `claude --agent <rol>`. Prueba que falla, código mínimo, triangular, refactorizar.
4. **PR a `develop`** (squash). CI prueba solo las unidades afectadas dentro de su imagen, las migraciones y la trazabilidad; `pr-convenciones` valida título, rama e issue. `revisor-seguridad` revisa. Merge solo con `ci-ok` en verde.
5. **Despliegue.** PR `develop → main` (merge commit) → `cd.yml` construye, publica en GHCR por SHA y despliega en el VPS. Urgencias: `hotfix/<área>/<issue>-<slug>` desde `main` → PR a `main` → `backmerge.yml` abre el PR de vuelta a `develop`.

Ramas: `<tipo>/<área>/<issue>-<slug>` con tipo `feat|fix|test|refactor|docs|chore|spec|ci|perf`, o `hotfix/<área>/<issue>-<slug>` desde `main`.
Commits y títulos de PR convencionales con alcance obligatorio: `feat(bff): emite token interno por aud` + `Refs #12`. Nunca `--no-verify`: GGA revisa cada commit. Nunca commits en `develop` ni en `main`.

## Reglas que no se rompen (D1–D12)

1. **Ningún token en el navegador.** Solo la cookie opaca `__Host-sid` (o `__Host-presid`) con `HttpOnly; Secure; SameSite=Strict; Path=/`.
2. **Mismo origen**: `/`, `/sso`, `/admin`, `/academico`, `/biblioteca`, `/bff/*`, `/graphql`. Sin CORS con credenciales.
3. **Los MFE solo llaman a través del contrato del shell** (`contracts/shell-api.md`).
4. **Tokens internos por servicio** (`contracts/token-interno/contrato.md`): ES256, `typ=at+jwt`, `aud` único, ≤ 300 s; cada backend valida todo y autoriza por rol y propiedad. Fallo cerrado.
5. **Solo `edge-proxy` publica puertos.**
6. **`/graphql` es el único endpoint de datos.** La imagen facial va por `multipart` a `/bff/auth/face/*`.
7. **El segundo factor se decide en el servidor.** MediaPipe solo guía.
8. **Biometría:** solo embeddings cifrados AES-256-GCM. Ninguna imagen facial en disco, logs, repo ni fixtures. Consentimiento LOPDP.
9. **Bloqueos:** 5 fallos faciales → 30 s; 50 acumulados → solo TOTP + reenrolamiento.
10. **Base de datos por servicio.** Relaciones entre bases solo por UUID lógico.
11. **Logs** con `correlation_id`; nunca contraseñas, cookies, tokens, TOTP, nonces, imágenes ni embeddings.
12. **Secretos** solo como Docker secrets (`infra/secrets/generar.sh`); el servicio no arranca si falta uno.
12b. **Migraciones** solo hacia adelante y compatibles con la versión anterior (expand/contract); las ejecuta `<svc>-migrate`, nunca la app al arrancar.
13. **Errores al cliente genéricos** (sin enumeración, sin `str(e)`).
14. **Sin CDN**: versiones fijadas, activos locales con SRI. Sin Swagger ni introspección en producción.

Si una tarea parece exigir romper una regla, detente y pregunta al coordinador.

## Memoria: qué se comparte y qué no

- **Compartido entre todos los agentes, solo porque la arquitectura lo exige**, y siempre por git y PR: este archivo, los `CLAUDE.md` de carpeta, `openspec/`, `contracts/`, `docs/adr/`.
- **Memoria de cada rol**: `.claude/rules/aprendizajes/<rol>.md`. Solo se carga al trabajar en la zona de ese rol y se revisa en el PR.
- **Desactivado**: la memoria automática de Claude Code en este proyecto (`autoMemoryEnabled: false`), porque sería una sola para todos los worktrees. Los roles no tienen acceso a Engram ni a otros MCP. El coordinador puede usar Engram solo para notas personales.
- Nada que otro agente necesite saber vive solo en una memoria: si importa, va a un archivo versionado.

## Pendientes que condicionan el diseño
No implementes un plan B sin ADR: federación con Hive Gateway vs endpoint por módulo (S1/S2), carga de remotos y Next.js (S2), `auth-svc` como OIDC o aserción propia, umbral τ, PAD y AWS Face Liveness (S3).
