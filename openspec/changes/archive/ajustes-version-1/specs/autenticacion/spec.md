# autenticacion — Delta del cambio `ajustes-version-1`

Fuente: issue #357. Contrato: `contracts/openapi/bff-auth.yaml` (`POST /bff/auth/password/cambio`, solo en `PENDIENTE_CAMBIO_PASSWORD`).

## MODIFIED Requirements

### Requisito: Cambio de contraseña seguro
El sistema DEBE exigir la contraseña actual al cambiarla. El cambio solo existe en el primer ingreso; cambiarla con sesión `ACTIVA`, y revocar entonces las demás sesiones, queda como trabajo futuro.

## REMOVED Scenarios

#### Scenario: [AUT-010] Cambio de contraseña revoca sesiones (retirado)
- **Nivel**: servicio
- Retirado (#357): no hay cambio de contraseña con sesión `ACTIVA`. Este bloque se elimina cuando `qa-aceptacion` borre su `test.fixme`; el ID no se reutiliza.

Texto anterior, de nivel `aceptacion`: con sesiones activas en dos navegadores, al cambiar la contraseña desde uno, la siguiente petición del otro recibe 401.
