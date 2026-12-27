# sesion — Delta del cambio `composicion-web-components`

Fuente: issue #53, ADR-0015 (`/sso` y `/admin` por ruta), decisión D4, `contracts/shell-api.md` («Excepciones por ruta»).

## MODIFIED Requirements

### Requisito: Cierre coordinado entre pestañas y MFE
El sistema DEBE propagar el fin de sesión a todas las pestañas y microfrontends mediante `BroadcastChannel('auth')`. En los documentos del shell lo publica el shell; en `/admin`, que no carga el shell, lo publica el adaptador del contrato de `mf-admin`.

#### Scenario: [SES-009] Logout cierra todas las pestañas
- **Nivel**: aceptacion
- **GIVEN** dos pestañas abiertas con sesión activa
- **WHEN** el usuario cierra sesión en una
- **THEN** la otra limpia su estado y redirige a `/sso` sin recargar manualmente

#### Scenario: [SES-010] Un 401 en cualquier MFE termina la sesión en la UI
- **Nivel**: aceptacion
- **WHEN** cualquier MFE recibe 401 del `bff`, sea un módulo montado en el shell (`mf-academico`, `mf-biblioteca`) o una aplicación por ruta (`mf-admin`)
- **THEN** se publica `session:ended` en `BroadcastChannel('auth')`: lo publica el shell para los módulos montados y el adaptador de `mf-admin` en `/admin`
- **AND** todos los MFE abiertos en cualquier pestaña limpian su caché y la pestaña que recibió el 401 termina en `/sso`

[SES-009] no cambia; se copia porque comparte requisito con [SES-010].
