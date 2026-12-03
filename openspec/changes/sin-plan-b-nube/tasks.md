# Tareas: sin plan B en la nube y tesis evaluada en local

| # | Tarea | Área (rama) | Rol | Escenarios | Depende de |
|---|---|---|---|---|---|
| 1 | ADR-0013, ADR-0014, cabecera de ADR-0010 y este cambio SDD (PR 1, issue #32) | `arquitectura` | `arquitecto` | PLT-004 (delta) | — |
| 2 | Diagramas y `arquitectura_diagramas_tesis.md`; incluye cruzar las secciones 4, 5 y 7 con los diagramas del #31 y las discrepancias de la sección 10 | `arquitectura` | `arquitecto` | — | 1 |
| 3 | `CLAUDE.md` raíz (incluye que R5 cite la excepción de `docker-compose.dev.yml` de ADR-0014) y `docs/runbooks/despliegue-y-rollback.md` | `coordinacion` | `coordinador` | — | 1 |
| 4 | `README.md` raíz | `documentador` | `documentador` | — | 1 |
| 5 | `scripts/ci_compose.py` (PLT-004 solo `net-bio`, con prueba que falle primero; comprueba que `docker-compose.dev.yml` solo publica en 127.0.0.1 y solo las bases), comentario de `docker-compose.yml`, excepción de `docker-compose.dev.yml` en `infra/CLAUDE.md`, VPS como demostración en `infra/CLAUDE.md` e `infra/secrets/README.md` | `infra` | `infra` | PLT-004 | 1 |
| 6 | `services/bio-svc/CLAUDE.md` (redes y τ) | `biometria` | `biometria` | — | 1 |
| 7 | Archivar el cambio: aplicar el delta a `openspec/specs/plataforma/spec.md` | `arquitectura` | `arquitecto` | PLT-004 | 5 |

Orden: 1 → 2 y como máximo 2 de 3-6 a la vez; 5 antes de 7. Las menciones de S3 en `.claude/agents/arquitecto.md` y `biometria.md` quedan en #29.
