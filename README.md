<!-- inicio:resumen -->
# tesis-microfrontends

Plataforma universitaria con microfrontends heterogéneos y SSO de dos factores (contraseña + rostro, con TOTP como alternativa). Trabajo de integración curricular.

## Objetivo

Construir una plataforma con microfrontends de tecnologías distintas (React, Next.js y Angular) detrás de un BFF único con cookie de sesión opaca y un SSO de dos factores: contraseña más reconocimiento facial, con TOTP como alternativa. La tesis se evalúa completa en un equipo local con Docker Compose (ADR-0014).
<!-- fin:resumen -->

<!-- inicio:indice-mapa -->
## Mapa del monorepo

Resumen. El detalle y las reglas R1–R15 están en [`CLAUDE.md`](CLAUDE.md).

| Carpeta | Qué es | Stack |
|---|---|---|
| `apps/shell` | Host de composición, `authFetch`, cliente GraphQL | React + Vite |
| `apps/mf-sso` | Login, TOTP, consentimiento, captura facial | React + MediaPipe |
| `apps/mf-admin` | Usuarios, roles, sesiones | Next.js (Multi-Zones) |
| `apps/mf-academico` | Materias, notas, calificación y asignación de semestre | React |
| `apps/mf-biblioteca` | Catálogo fijo y reservas | Angular |
| `services/bff` | Sesión, CSRF, tokens internos, JWKS, enrutador `/graphql/<módulo>` | NestJS |
| `services/auth-svc` | Identidad, contraseñas, TOTP, bloqueos, consentimiento | FastAPI |
| `services/bio-svc` | Retos de vida, PAD, embeddings cifrados | FastAPI + DeepFace + Silent-Face |
| `services/admin-svc` | Servicio GraphQL de dominio: administración | NestJS |
| `services/academico-svc` | Servicio GraphQL de dominio: académico | Spring Boot |
| `services/biblioteca-svc` | Servicio GraphQL de dominio: biblioteca | Laravel + Lighthouse |
| `packages/` | Tipos y utilidades compartidas por los frontends | TypeScript |
| `infra/` | Compose, borde, entorno de demostración (extra), secretos | Docker Compose, Caddy |
| `tests/` | Aceptación (ATDD), carga y seguridad | Playwright, k6 |
| `openspec/`, `contracts/`, `docs/adr/` | Especificaciones, contratos y decisiones | Markdown, OpenAPI, SDL |
| `docs/` | Documentación y evidencias | Markdown |
<!-- fin:indice-mapa -->

## Levantar en local

El entorno de evaluación usa solo el compose base, `infra/compose/docker-compose.yml`, sin `docker-compose.dev.yml` (ADR-0014). La orden concreta para levantarlo se define en la fase 7 de la tesis y se añadirá aquí entonces.

Mientras tanto:

```bash
make secretos                       # genera los Docker secrets en .secrets/ (infra/secrets/generar.sh)
bash scripts/verificar_repo.sh      # verificación estática del repositorio
make ci SERVICE=apps/shell          # CI de una unidad (cada unidad expone su propio Makefile)
```

No uses `make up` para la evaluación: construye y levanta con `docker-compose.dev.yml` (solo para depurar, ADR-0014).

<!-- inicio:indice-docs -->
## Documentación

- `docs/arquitectura/`: diagramas y decisiones D1–D12 (`arquitectura_diagramas_tesis.md`), repositorio y CI/CD (`repositorio-y-cicd.md`).
- `docs/adr/`: decisiones de arquitectura (ADR-0010 a ADR-0024, sin ADR-0017; ADR-0020, ADR-0022 y ADR-0023 están propuestas).
- `openspec/`: comportamiento acordado con escenarios con ID (`openspec/specs/`) y cambios en curso (`openspec/changes/`).
- `contracts/`: contratos entre piezas (por ejemplo, `contracts/shell-api.md`).
<!-- fin:indice-docs -->

## Alcance del VPS

El VPS con CD desde `main` (`docs/arquitectura/repositorio-y-cicd.md`, `docs/runbooks/despliegue-y-rollback.md`) es un **entorno de demostración (extra)** fuera de la tesis (ADR-0014). No es producción ni entorno de evaluación, y ningún resultado de la tesis se mide allí.
