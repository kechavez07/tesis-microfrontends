# autorizacion-interna — Delta del cambio `modulos-de-negocio`

Fuente: ADR-0020, decisiones D5 y D12, diagramas 4 y 5. Contrato: `contracts/token-interno/contrato.md` (sección «Intercambio»).

## ADDED Requirements

### Requisito: Intercambio de token solo de `admin-svc` a `auth-svc`
El `bff` DEBE exponer `POST /internal/token/intercambio` solo en la red interna y DEBE firmar un token `aud=auth-svc` únicamente cuando recibe un token interno válido con `aud=admin-svc`, `ADMIN` en `roles` y un `sid` de una sesión `ACTIVA`. El token emitido DEBE conservar `sub`, `roles`, `amr` y `sid`, llevar `act.sub = "admin-svc"`, un `jti` nuevo y un `exp` no posterior al del token recibido. Cualquier otro caso DEBE responder 401 o 403 genérico sin llamar al firmador. `auth-svc` DEBE aceptar sus endpoints `/admin/usuarios*` solo con `ADMIN` en `roles` y `act.sub = "admin-svc"`.

#### Scenario: [TOK-019] El intercambio solo firma `admin-svc` → `auth-svc` para un administrador con sesión activa
- **Nivel**: servicio
- **GIVEN** una sesión `ACTIVA` con `roles = ["ADMIN"]` y un token válido `aud=admin-svc` de esa sesión
- **WHEN** se llama a `POST /internal/token/intercambio` pidiendo `aud=auth-svc`
- **THEN** responde un token `typ=at+jwt` con `aud=auth-svc`, el mismo `sub`, `roles`, `amr` y `sid`, `act = {"sub": "admin-svc"}`, `jti` distinto del recibido y `exp` ≤ `exp` del recibido
- **AND** responde 401 sin firmar con un token `aud=academico-svc`, con uno vencido o con `alg=HS256`
- **AND** responde 403 sin firmar cuando se pide `aud` `bio-svc`, `academico-svc` o `biblioteca-svc`, cuando `roles` no contiene `ADMIN` y cuando la sesión del `sid` está revocada
- **AND** `GET /internal/token/intercambio` y `POST /internal/token/intercambio` desde el `edge-proxy` responden 404

#### Scenario: [TOK-020] `auth-svc` exige el actor `admin-svc` en la administración de usuarios
- **Nivel**: servicio
- **GIVEN** un token válido `aud=auth-svc` con `roles = ["ADMIN"]` emitido por el `bff` sin `act`, y otro obtenido por intercambio con `act.sub = "admin-svc"` y `roles = ["DOCENTE"]`
- **WHEN** cada uno llama a los endpoints `/admin/usuarios*` de `auth-svc`
- **THEN** ambos responden 403 genérico sin leer ni modificar usuarios
- **AND** un token obtenido por intercambio con `roles = ["ADMIN"]` y `act.sub = "admin-svc"` sí lista los usuarios

### Requisito: Revocación de las sesiones de un usuario a petición de `admin-svc`
El `bff` DEBE exponer `POST /internal/sesiones/revocacion` solo en la red interna, con las mismas comprobaciones del token recibido que el intercambio, y DEBE borrar todas las sesiones de `user_sessions:{usuario_id}` del usuario indicado. La operación DEBE ser idempotente.

#### Scenario: [TOK-021] La revocación interna borra todas las sesiones del usuario y nada más
- **Nivel**: servicio
- **GIVEN** un usuario U con dos sesiones `ACTIVA` en Redis, otro usuario V con una, y un token válido `aud=admin-svc` de un administrador con sesión `ACTIVA`
- **WHEN** se llama dos veces a `POST /internal/sesiones/revocacion` con `usuario_id = U`
- **THEN** las dos llamadas responden 204, las dos sesiones de U y `user_sessions:{U}` desaparecen y la sesión de V sigue
- **AND** con un token `aud=admin-svc` sin `ADMIN` en `roles` responde 403 y no borra nada
