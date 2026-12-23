# ADR-0022: Tres roles; `BIBLIOTECARIO` queda fuera del alcance

- **Estado:** Aceptado
- **Situación en `develop` (2026-12-23):** vigente en el alcance, los contratos, las specs y los diagramas; esta es la decisión que cierra #154. Falta retirar `BIBLIOTECARIO` del código de `auth-svc` y del `bff`, del comentario de la prueba de [FE-003] y de `services/biblioteca-svc/CLAUDE.md` (tareas 9, 10, 3 y 20 de `openspec/changes/archive/modulos-de-negocio/tasks.md`).
- **Fecha:** 2026-12-10
- **Decisiones afectadas:** D5 (claim `roles` del token interno)
- **Diagramas afectados:** 1 (contexto: actor «Bibliotecario» y su relación), 6 (`rol.codigo`)
- **Issue:** #154

## Contexto

`docs/arquitectura/alcance-funcional.md` (decidido el 3–4 de diciembre) define tres roles: `estudiante`, `docente` y `administrador`. La biblioteca se limita a buscar, reservar y cancelar las reservas propias; no hay préstamos, devoluciones ni gestión de catálogo (el catálogo es fijo, cargado de `docs/datos/libros.json`).

Aun así, `BIBLIOTECARIO` sigue en el diagrama 1 (actor), en el diagrama 6 (ENUM `rol.codigo`), en el claim `roles` del token interno, en el tipo `Rol` de `contracts/shell-api.md`, en el enum de `contracts/openapi/bff-auth.yaml` y en [FE-003], además de en código de `bff` y `auth-svc`.

## Decisión

Los roles son exactamente `ESTUDIANTE`, `DOCENTE` y `ADMIN`. `BIBLIOTECARIO` se retira de documentos, contratos y escenarios. En biblioteca, buscar, reservar y cancelar las propias reservas es de `ESTUDIANTE` y `DOCENTE`; `ADMIN` no tiene operaciones de biblioteca porque el catálogo es fijo.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Mantener `BIBLIOTECARIO` con préstamos y devoluciones | Fuera del alcance decidido; añade un flujo, escenarios y semillas que la tesis no evalúa. |
| Mantenerlo en el enum sin operaciones | Un rol sin permisos confunde la autorización y las pruebas de IDOR. |

## Consecuencias

- **Contratos:** `contracts/token-interno/contrato.md` (claim `roles`), `contracts/shell-api.md` (`Rol`) y `contracts/openapi/bff-auth.yaml` 0.3.0 (`Sesion.roles`) sin `BIBLIOTECARIO`. Quitar un valor de un enum rompe a quien lo emita; ningún usuario lo tiene asignado.
- **Escenarios:** [FE-003] cita tres roles (cambio `modulos-de-negocio`, sección «Alineación»).
- **Código (otras zonas, tareas en `openspec/changes/archive/modulos-de-negocio/tasks.md`):** `auth-svc` retira el rol con una migración hacia adelante (R13) y actualiza `ROLE_CODES`; el `bff` lo quita de `ROLES` y del tipo `Role`; `qa-aceptacion` ajusta el comentario de la prueba de [FE-003]; `apps/mf-biblioteca/CLAUDE.md` y `services/biblioteca-svc/CLAUDE.md` dejan de citarlo.
- **Trabajo futuro:** préstamos, devoluciones y un rol de gestión del catálogo, si la plataforma se ampliara.
