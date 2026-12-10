# composicion-frontend — Delta del cambio `primer-ingreso-y-enrolamiento`

Fuente: issue #82 (opción A), ADR-0016, decisiones D3 y D4, `contracts/shell-api.md` («Sesión pendiente de enrolamiento»).

## ADDED Requirements

### Requisito: El shell no monta módulos con la sesión pendiente de enrolamiento
Si `GET /bff/session` responde `estado = PENDIENTE_ENROLAMIENTO`, el shell NO DEBE montar ningún MFE de dominio ni llamar a `/graphql/*`, y DEBE llevar al usuario a `/sso` para completar las condiciones y el registro del rostro. Un 403 de `/graphql/*` NO DEBE tratarse como fin de sesión.

#### Scenario: [FE-008] El shell lleva a /sso una sesión pendiente de enrolamiento
- **Nivel**: aceptacion
- **GIVEN** un navegador con una sesión en `PENDIENTE_ENROLAMIENTO`
- **WHEN** abre `/`, `/academico` o `/biblioteca`
- **THEN** termina en `/sso` mostrando el paso de condiciones o de registro del rostro
- **AND** durante el recorrido no se pide ningún `manifest.json` ni script de `/mf/academico/` o `/mf/biblioteca/` ni ningún documento de `/admin` (ADR-0015), y no hay ninguna petición a `/graphql/*`
- **AND** no se publica `session:ended` en `BroadcastChannel('auth')` y la cookie sigue siendo válida (`GET /bff/session` responde 200)
