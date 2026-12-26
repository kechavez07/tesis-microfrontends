# Propuesta: ajustar AUT-010, FE-022 y BIO-032 a lo que hace la versión 1

- **Issue:** #357
- **ADR:** ADR-0017 (control 3). AUT-010 y FE-022 no cambian ninguna decisión.
- **Decisiones que toca:** D4 (revocación de sesiones), D9 (controles en el servidor), D11 (un control fallido cuenta como fallo facial, sin cambios).

## Problema

Tres escenarios exigen algo que la versión 1 no tiene:

1. [AUT-010] pide revocar sesiones al cambiar la contraseña con sesión activa. El contrato y el alcance solo permiten cambiarla en el primer ingreso (`PENDIENTE_CAMBIO_PASSWORD`).
2. [FE-022] pide abrir un diálogo en cada módulo, y ningún módulo tiene diálogos.
3. [BIO-032] pide rechazar mascarilla y gafas de sol. Los landmarks no permiten detectarlas y las heurísticas detectaron 23 de 49 gafas y 11 de 24 mascarillas (#68).

## Alcance

1. [AUT-010] se retira; la función queda como trabajo futuro. El requisito conserva la exigencia de la contraseña actual.
2. [FE-022] comprueba lo mismo con un recorrido por pantallas que existen. El requisito y `contracts/shell-api.md` siguen obligando a que un futuro diálogo quede dentro del `shadowRoot`.
3. [BIO-032] exige landmarks de la cara. Detectar mascarilla y gafas de sol queda como limitación declarada y trabajo futuro. Las descripciones de `auth-bio.yaml` y `auth-svc.yaml` lo recogen, sin cambios de esquema.

## Fuera de alcance

- Cambios en `scripts/trazabilidad.py`.
- El identificador `no_occlusion` y el `motivo` `FALLO_CALIDAD`: no cambian.

## Escenarios

- **Retirado:** `AUT-010`. Su ID queda ocupado y no se reutiliza. Su `test.fixme` se borró en #361 y su bloque se eliminó de `openspec/specs/autenticacion/spec.md` en #366; el texto anterior se conserva en el delta de este cambio.
- **Modificados sin cambio de ID:** `FE-022` (`aceptacion`) y `BIO-032` (`servicio`).
