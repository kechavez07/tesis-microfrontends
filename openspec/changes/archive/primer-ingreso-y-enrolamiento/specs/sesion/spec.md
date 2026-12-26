# sesion — Delta del cambio `primer-ingreso-y-enrolamiento`

Fuente: issue #82 (opción A, comentario del 5-dic), ADR-0016, decisiones D1, D4, D5 y D9, diagrama 8 (estado `PENDIENTE_ENROLAMIENTO` y sus transiciones). Contrato: `contracts/openapi/bff-auth.yaml` (versión 0.2.0, «Lista blanca de `PENDIENTE_ENROLAMIENTO`»).

`PENDIENTE_ENROLAMIENTO` es un estado de sesión con `__Host-sid` y `amr = ["pwd","otp"]` que todavía no da acceso a datos. Lo protegen dos capas independientes: la lista blanca de rutas del `bff` ([SES-015], [SES-016]) y la negativa del emisor a firmar tokens para los servicios de dominio ([TOK-017]).

## ADDED Requirements

### Requisito: Acceso restringido en PENDIENTE_ENROLAMIENTO
En `PENDIENTE_ENROLAMIENTO`, el `bff` DEBE permitir solo `GET /bff/session`, `POST /bff/auth/logout`, `GET /bff/auth/condiciones`, `POST /bff/auth/condiciones/aceptacion`, `POST /bff/auth/face/enroll/challenge` y `POST /bff/auth/face/enroll`, y DEBE responder 403 a cualquier otra ruta, incluida cualquiera que no esté registrada en la lista (fallo cerrado). Responde 403, no 401, para que el shell no lo trate como fin de sesión. El estado DEBE durar como máximo 15 min desde su creación, aunque haya actividad.

#### Scenario: [SES-015] GraphQL responde 403 en PENDIENTE_ENROLAMIENTO
- **Nivel**: aceptacion
- **GIVEN** una sesión en `PENDIENTE_ENROLAMIENTO` con `__Host-sid` y `X-CSRF-Token` válidos
- **WHEN** envía `POST /graphql/admin`, `POST /graphql/academico` y `POST /graphql/biblioteca` con una operación válida
- **THEN** las tres responden 403 con `{error: "prohibido"}`, no 401
- **AND** después, `GET /bff/session` con la misma cookie responde 200 con `estado: "PENDIENTE_ENROLAMIENTO"`

#### Scenario: [SES-016] La lista blanca de PENDIENTE_ENROLAMIENTO falla cerrada
- **Nivel**: servicio
- **GIVEN** una sesión en `PENDIENTE_ENROLAMIENTO` con CSRF válido y una ruta `GET /bff/prueba-no-listada` registrada solo en la prueba, fuera de la lista blanca
- **WHEN** llama a esa ruta, a `POST /graphql/<módulo>`, a `POST /bff/auth/consentimiento/revocacion`, a `POST /bff/auth/totp` o a `POST /bff/auth/face/challenge`
- **THEN** todas responden 403 `{error: "prohibido"}`, el manejador de la ruta no se ejecuta, no se llama a ningún servicio y no se emite ningún token interno
- **AND** las seis rutas de la lista blanca sí llegan a su manejador

#### Scenario: [SES-017] PENDIENTE_ENROLAMIENTO caduca a los 15 minutos aunque haya actividad
- **Nivel**: servicio
- **GIVEN** una sesión creada en `PENDIENTE_ENROLAMIENTO` que hace `GET /bff/session` cada minuto
- **WHEN** se cumplen 15 min desde su creación sin haber registrado el rostro
- **THEN** la siguiente petición responde 401 y `sess:{sid_hash}` ya no existe en `session-store`
- **AND** el TTL de `sess:{sid_hash}` nunca supera los segundos que faltan para esos 15 min

### Requisito: Registrar el rostro activa la sesión
Solo un enrolamiento correcto DEBE pasar la sesión de `PENDIENTE_ENROLAMIENTO` a `ACTIVA`. Al hacerlo, el `bff` DEBE regenerar el identificador de sesión y el secreto CSRF ([SES-003]), y `auth-svc` DEBE pasar la fila `sesion` a `ACTIVA`. Un enrolamiento fallido NO DEBE cambiar el estado.

#### Scenario: [SES-018] Registrar el rostro pasa la sesión a ACTIVA
- **Nivel**: servicio
- **GIVEN** una sesión en `PENDIENTE_ENROLAMIENTO` con consentimiento vigente y un reto de enrolamiento vigente
- **WHEN** `POST /bff/auth/face/enroll` termina con 201 `{resultado: "ENROLADO"}`
- **THEN** la respuesta lleva `Set-Cookie: __Host-sid` con un identificador distinto del anterior, y la cookie anterior recibe 401
- **AND** `GET /bff/session` con la cookie nueva responde `estado: "ACTIVA"` y un `csrfToken` distinto del anterior
- **AND** `user_sessions:{U}` contiene el `sid_hash` nuevo y no el anterior
- **AND** la fila `sesion` de `auth-db` tiene `estado = ACTIVA`, y a partir de ahí rigen la inactividad de 15 min y la expiración absoluta de 8 h ([SES-006], [SES-007])

#### Scenario: [SES-019] Un enrolamiento fallido no activa la sesión
- **Nivel**: servicio
- **GIVEN** una sesión en `PENDIENTE_ENROLAMIENTO`
- **WHEN** `POST /bff/auth/face/enroll` responde 409 (reto inválido) o 422 (enrolamiento no superado)
- **THEN** la respuesta no lleva `Set-Cookie`, `GET /bff/session` sigue respondiendo `estado: "PENDIENTE_ENROLAMIENTO"` y `POST /graphql/<módulo>` sigue respondiendo 403
