# autenticacion — Delta del cambio `huecos-spec-tabla-pr2`

Fuente: issue #36 (hueco c), decisión D11, diagrama 5 (STRIDE de P4) y diagrama 8 (estados pendientes). Contratos: `contracts/openapi/bff-auth.yaml` (`POST /bff/auth/totp`) y `contracts/openapi/auth-svc.yaml` (`POST /totp`).

El límite por IP en el `bff` para `/bff/auth/*` se descarta de forma explícita (justificación en `design.md`, sección «Límite por IP: descartado»). Estos dos escenarios cierran el hueco que el descarte deja abierto: la fuerza bruta del TOTP por quien ya conoce la contraseña.

## ADDED Requirements

### Requisito: Límite de intentos de TOTP por presesión y por cuenta
El sistema DEBE eliminar la presesión tras 5 códigos TOTP fallidos en ella, y DEBE bloquear la cuenta 15 min tras 5 fallos de TOTP acumulados en la cuenta, aunque se repartan entre presesiones distintas. Durante el bloqueo, el paso de contraseña DEBE responder la misma respuesta uniforme de [AUT-004] y el paso TOTP DEBE rechazar incluso un código válido.

#### Scenario: [AUT-011] Cinco TOTP fallidos en una presesión la eliminan
- **Nivel**: servicio
- **GIVEN** una presesión (`PENDIENTE_TOTP` o `PENDIENTE_ROSTRO`) con 4 códigos TOTP fallidos
- **WHEN** envía `POST /bff/auth/totp` con un quinto código incorrecto
- **THEN** responde 401 genérico con `Set-Cookie: __Host-presid=; Max-Age=0`
- **AND** `presess:{presid_hash}` ya no existe en `session-store`
- **AND** un `POST /bff/auth/totp` posterior con esa cookie y un código válido recibe 401 y no crea `__Host-sid`

#### Scenario: [AUT-012] Cinco TOTP fallidos acumulados en la cuenta la bloquean 15 minutos
- **Nivel**: servicio
- **GIVEN** un usuario con 4 fallos de TOTP acumulados en `estado_bloqueo.fallos_totp`, repartidos entre presesiones distintas y sin un TOTP correcto entre ellos
- **WHEN** falla un quinto código TOTP desde una presesión nueva
- **THEN** la cuenta queda bloqueada hasta `now() + 15 min` y se registra `intento_autenticacion` con `factor = TOTP` y `resultado = BLOQUEADO`
- **AND** durante el bloqueo, `POST /bff/auth/password` con la contraseña correcta responde lo mismo que en [AUT-004] y no crea `__Host-presid`
- **AND** durante el bloqueo, un TOTP válido enviado desde una presesión que ya existía se rechaza con 401 genérico
- **AND** un TOTP correcto fuera del bloqueo pone `fallos_totp = 0`
