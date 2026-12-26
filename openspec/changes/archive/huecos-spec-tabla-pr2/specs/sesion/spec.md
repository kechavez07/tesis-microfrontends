# sesion — Delta del cambio `huecos-spec-tabla-pr2`

Fuente: issue #36 (hueco a), decisiones D1, D4, D5 y D12 (R10), diagramas 4 (fragmento logout), 6 (`sesion.revocada_en`) y 8 (ACTIVA → REVOCADA). Contratos: `contracts/openapi/bff-auth.yaml` (`POST /bff/auth/logout`) y `contracts/openapi/auth-svc.yaml` (`POST /sesiones/{sesion_ref}/revocacion`).

## ADDED Requirements

### Requisito: Logout revocado en el servidor y registrado por su dueño
Al cerrar sesión, el `bff` DEBE eliminar la sesión de `session-store` y expirar la cookie, y DEBE pedir a `auth-svc` que registre `revocada_en` y `motivo_revocacion = LOGOUT` en `auth-db`. El `bff` NO DEBE escribir en `auth-db` (R10). La revocación en Redis NO DEBE depender de que `auth-svc` responda.

#### Scenario: [SES-011] Logout invalida la cookie de inmediato
- **Nivel**: aceptacion
- **GIVEN** una sesión ACTIVA con `__Host-sid` y `X-CSRF-Token` válidos
- **WHEN** envía `POST /bff/auth/logout`
- **THEN** recibe 204 con `Set-Cookie: __Host-sid=; Max-Age=0` y los atributos `HttpOnly; Secure; SameSite=Strict; Path=/`
- **AND** una petición posterior a `GET /bff/session` o `POST /graphql/<módulo>` con la cookie anterior recibe 401

#### Scenario: [SES-012] El bff borra la sesión y auth-svc registra la revocación
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA `sess:{sid_hash}` con `sesion_ref` del usuario U
- **WHEN** el `bff` atiende `POST /bff/auth/logout`
- **THEN** `sess:{sid_hash}` ya no existe y `sid_hash` ya no pertenece a `user_sessions:{U}`
- **AND** el `bff` llama a `POST /sesiones/{sesion_ref}/revocacion` de `auth-svc` con `{motivo: "LOGOUT"}` y un token interno `aud=auth-svc`, `sub=U`
- **AND** en `auth-db` la fila `sesion` con `id = sesion_ref` tiene `estado = REVOCADA`, `revocada_en` no nulo y `motivo_revocacion = LOGOUT`
- **AND** el `bff` no abre ninguna conexión a `auth-db`

#### Scenario: [SES-013] El logout no depende de auth-svc
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA y `auth-svc` que no responde o responde 5xx
- **WHEN** el `bff` atiende `POST /bff/auth/logout`
- **THEN** responde 204 y expira la cookie, y `sess:{sid_hash}` ya no existe
- **AND** registra un error con `correlation_id` y `sesion_ref`, sin la cookie, el `sid` ni el token interno (R11)

#### Scenario: [SES-014] Logout sin CSRF válido no cierra la sesión
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA
- **WHEN** llega `POST /bff/auth/logout` sin `X-CSRF-Token`, con uno distinto del secreto de la sesión o con `Origin` ajeno
- **THEN** responde 403, la sesión sigue en `session-store` y no se llama a `auth-svc`
