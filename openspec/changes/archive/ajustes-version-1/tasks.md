# Tareas: ajustar AUT-010, FE-022 y BIO-032 a lo que hace la versión 1

| # | Tarea | Área | Rol | Escenarios | Depende de | Estado |
|---|---|---|---|---|---|---|
| 1 | Deltas, ADR-0017, alcance, descripciones de `auth-bio.yaml` y `auth-svc.yaml` y diagramas 3, 6, 7, 8 y 9; aplicar los deltas a `openspec/specs/` y archivar el cambio | `openspec/`, `contracts/`, `docs/` | `arquitecto` | AUT-010, FE-022, BIO-032 | — | Hecho en el PR de la issue #357 |
| 2 | Borrar el `test.fixme` de AUT-010 y sustituir el de FE-022 por la prueba real | `tests/acceptance` | `qa-aceptacion` | AUT-010, FE-022 | 1 | Hecho en el PR de la issue #361 |
| 3 | Eliminar el bloque de AUT-010 de `openspec/specs/`, con el recuento de `CLAUDE.md` (`coordinador`) en el mismo PR | `openspec/` | `arquitecto` | AUT-010 | 2 | Hecho en el PR de la issue #366 |
| 4 | Adaptador del control 3 con landmarks | `services/bio-svc` | `biometria` | BIO-032 | 1 | Pendiente (#68) |

El cambio se crea y se archiva en el mismo PR, como `aut-006-rechazos-sin-intento`.
