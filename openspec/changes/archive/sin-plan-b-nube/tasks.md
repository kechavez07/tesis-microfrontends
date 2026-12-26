# Tareas: sin plan B en la nube y tesis evaluada en local

| # | Tarea | Área (rama) | Rol | Escenarios | Depende de | Estado |
|---|---|---|---|---|---|---|
| 1 | ADR-0013, ADR-0014, cabecera de ADR-0010 y este cambio SDD (PR 1, issue #32) | `arquitectura` | `arquitecto` | PLT-004 (delta) | — | Hecho (PR #33, issue #32) |
| 2 | Diagramas y `arquitectura_diagramas_tesis.md`; incluye cruzar las secciones 4, 5 y 7 con los diagramas del #31 y las discrepancias de la sección 10. Añade el delta de PLT-011 (issue #34) | `arquitectura` | `arquitecto` | PLT-011 (delta) | 1 | Hecho (PR #37, issue #34) |
| 3 | `CLAUDE.md` raíz (incluye que R5 cite la excepción de `docker-compose.dev.yml` de ADR-0014) y `docs/runbooks/despliegue-y-rollback.md` | `coordinacion` | `coordinador` | — | 1 | Pendiente (issue #40) |
| 4 | `README.md` raíz | `documentador` | `documentador` | — | 1 | Pendiente (issue #41) |
| 5a | `scripts/ci_compose.py`: PLT-004 solo `net-bio`, con prueba que falle primero; borra el comentario del plan B de `docker-compose.yml` y cambia «gateway» por `bff` en sus comentarios; excepción de `docker-compose.dev.yml` en `infra/CLAUDE.md`; VPS como entorno de demostración (extra) en `infra/CLAUDE.md` e `infra/secrets/README.md`. Sin modo `--dev` y sin cambios en `compose-valido` | `infra` | `infra` | PLT-004 | 1 | Hecho (PR #38, issue #35) |
| 5b | `scripts/ci_compose.py`: modo `--dev` que comprueba PLT-011 sobre base + `docker-compose.dev.yml`, con prueba que falle primero; el trabajo `compose-valido` lo ejecuta sobre base + dev. La prueba cita `[PLT-011]`, que ya está en `openspec/specs/` tras la tarea 7 | `infra` | `infra` | PLT-011 | 7 | Pendiente (issue #42; PLT-011 SIN TEST; bloquea el PR `develop → main`) |
| 6 | `services/bio-svc/CLAUDE.md` (redes y τ) | `biometria` | `biometria` | — | 1 | Pendiente (issue #43) |
| 7 | Archivar el cambio: aplicar a `openspec/specs/plataforma/spec.md` `PLT-004` modificado y `PLT-011` nuevo; `PLT-011` queda SIN TEST en la trazabilidad hasta 5b | `arquitectura` | `arquitecto` | PLT-004, PLT-011 | 2, 5a | Hecho en el PR de la issue #39 |

Orden: 1 → 2 y como máximo 2 de 3-6 a la vez; 2 y 5a antes de 7; 7 antes de 5b. Las menciones de S3 en `.claude/agents/arquitecto.md` y `biometria.md` quedan en #29.
