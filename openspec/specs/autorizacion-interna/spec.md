# autorizacion-interna — Especificación

## Propósito
Propagación de identidad del BFF a los servicios con tokens internos de vida corta y audiencia única, validados por cada servicio con fallo cerrado. Fuente: diagrama 4, decisiones D5 y D7, `contracts/token-interno/contrato.md`. Corrige los hallazgos #8 y #14 de LoginSWS.

## Requisitos

### Requisito: Token interno por servicio
El `bff` DEBE emitir por cada llamada un JWT ES256 con `typ=at+jwt`, `aud` único del destino y vida ≤ 300 s, y NO DEBE reenviar la cookie ni un token del usuario.

#### Scenario: [TOK-001] Cada servicio recibe su propia audiencia
- **Nivel**: servicio
- **WHEN** el `bff` reenvía una operación de `/graphql/biblioteca` a `biblioteca-svc` y otra de `/graphql/academico` a `academico-svc`
- **AND** reenvía una segunda operación de `/graphql/academico` a `academico-svc`
- **THEN** cada servicio recibe un token distinto con `aud` igual a su nombre, y `aud` es una cadena, no un arreglo
- **AND** los dos tokens recibidos por `academico-svc` tienen `jti` distintos

#### Scenario: [TOK-002] Vida máxima de 300 segundos
- **Nivel**: servicio
- **THEN** todo token emitido cumple `exp - iat ≤ 300` y tiene `jti` único

### Requisito: Validación estricta en cada servicio
Cada servicio DEBE rechazar con 401 cualquier token que falle firma, `alg`, `iss`, `aud`, `typ` o `exp`. Este requisito se verifica en cada uno de los cinco servicios consumidores.

#### Scenario: [TOK-003] Audiencia de otro servicio se rechaza
- **Nivel**: servicio
- **WHEN** un servicio recibe un token válido con `aud` de otro servicio
- **THEN** responde 401

#### Scenario: [TOK-004] Algoritmo none o HS256 se rechaza
- **Nivel**: servicio
- **WHEN** recibe un token con `alg=none`, o con `HS256` firmado usando la clave pública como secreto
- **THEN** responde 401

#### Scenario: [TOK-005] Token expirado se rechaza
- **Nivel**: servicio
- **WHEN** `exp` está en el pasado más allá de la tolerancia de 30 s
- **THEN** responde 401

#### Scenario: [TOK-006] kid desconocido refresca el JWKS una vez
- **Nivel**: servicio
- **WHEN** llega un `kid` que no está en caché
- **THEN** el servicio descarga el JWKS una vez; si sigue sin existir, responde 401

#### Scenario: [TOK-007] Identidad por cabeceras se ignora
- **Nivel**: servicio
- **WHEN** una petición trae `X-User-Id` o similar sin token válido
- **THEN** responde 401

### Requisito: Autorización por rol y propiedad
Cada servicio DEBE autorizar por rol y comprobar la propiedad del recurso.

#### Scenario: [TOK-008] Mis préstamos solo devuelve los del usuario
- **Nivel**: aceptacion
- **GIVEN** dos estudiantes con préstamos
- **WHEN** el estudiante A consulta `MisPrestamos`
- **THEN** solo recibe sus préstamos

#### Scenario: [TOK-009] Acceso al recurso de otro usuario se rechaza (IDOR)
- **Nivel**: servicio
- **WHEN** el estudiante A pide por ID un préstamo o una calificación del estudiante B
- **THEN** recibe `FORBIDDEN` y se registra en auditoría

#### Scenario: [TOK-010] Rol insuficiente devuelve FORBIDDEN
- **Nivel**: aceptacion
- **WHEN** un ESTUDIANTE ejecuta una operación de `admin-svc`
- **THEN** recibe un error GraphQL `FORBIDDEN` sin detalle interno

#### Scenario: [TOK-011] Token rechazado por un servicio GraphQL de dominio no se reintenta
- **Nivel**: servicio
- **WHEN** un servicio GraphQL de dominio devuelve 401 interno
- **THEN** el `bff` responde un error genérico, registra el evento y no reintenta con otra audiencia

### Requisito: `sub=bff` solo en la llamada de contraseña
El `bff` DEBE emitir `sub=bff`, `roles = []` y sin `amr` solo en la llamada a `POST /password` de `auth-svc`. `auth-svc` DEBE aceptar `sub=bff` únicamente en ese endpoint, y todo consumidor DEBE rechazar con 401 un token con `sub=bff` en cualquier otro endpoint.

#### Scenario: [TOK-016] Un token con sub=bff solo abre el endpoint de contraseña
- **Nivel**: servicio
- **GIVEN** un token interno válido en firma, `alg`, `typ`, `iss`, `aud` y `exp`, con `sub = "bff"` y `roles = []`
- **WHEN** se presenta en `POST /password` de `auth-svc`
- **THEN** `auth-svc` lo acepta y procesa la credencial
- **AND** cuando el mismo tipo de token (con su `aud` correspondiente) se presenta en `POST /totp`, `POST /face/challenge`, `POST /sesiones/{sesion_ref}/revocacion` o `GET /perfil` de `auth-svc`, o en `/graphql` de `admin-svc`, `academico-svc` o `biblioteca-svc`, el servicio responde 401 sin procesar la petición

### Requisito: Sin token para los servicios de dominio fuera de ACTIVA
El emisor de tokens internos del `bff` DEBE negarse a firmar un token con `aud` `admin-svc`, `academico-svc` o `biblioteca-svc` si la sesión no está en `ACTIVA`, y uno con `aud=bio-svc` si no está en `PENDIENTE_ROSTRO`, `PENDIENTE_ENROLAMIENTO` o `ACTIVA`. La comprobación DEBE vivir en el propio emisor, no solo en el enrutador. Para `aud` `auth-svc` y `bio-svc` DEBE seguir emitiendo en `PENDIENTE_ENROLAMIENTO`, porque el enrolamiento los necesita.

#### Scenario: [TOK-017] El emisor no firma tokens de dominio si la sesión no está ACTIVA
- **Nivel**: servicio
- **GIVEN** una sesión en `PENDIENTE_ENROLAMIENTO` con `amr = ["pwd","otp"]`, y una presesión en `PENDIENTE_TOTP`
- **WHEN** se invoca directamente el emisor de tokens del `bff`, sin pasar por la lista blanca, para `aud` `admin-svc`, `academico-svc` y `biblioteca-svc` con cada una
- **THEN** cada invocación falla con un error de autorización y no se firma ningún JWT (el firmador no se llama)
- **AND** con la sesión en `PENDIENTE_ENROLAMIENTO`, el emisor sí firma tokens con `aud` `auth-svc` y `bio-svc`
- **AND** con una sesión en `ACTIVA`, el emisor firma tokens para los tres servicios de dominio
- **AND** con presesiones en `PENDIENTE_TOTP`, `PENDIENTE_CAMBIO_PASSWORD` y `PENDIENTE_CONFIG_TOTP`, el emisor no firma con `aud=bio-svc` (sí con `aud=auth-svc`), y con una en `PENDIENTE_ROSTRO` sí firma con `aud=bio-svc`

### Requisito: Token de supresión limitado a borrar la plantilla de su sujeto
`bio-svc` DEBE aceptar el token de supresión de `auth-svc` (ADR-0019) solo en `DELETE /plantillas/{usuario_ref}`, solo con `sub` igual a `{usuario_ref}` y el claim `creadas_antes` igual al parámetro de la ruta, y una sola vez por `jti`, y DEBE rechazarlo con 401 en cualquier otro caso. Ningún consumidor de tokens internos DEBE aceptarlo.

#### Scenario: [TOK-018] El token de supresión solo borra la plantilla de su sujeto, una vez
- **Nivel**: servicio
- **GIVEN** un token válido con `typ=supresion+jwt`, `iss=auth-svc`, `aud=bio-svc`, `sub=U`, `creadas_antes=T` y `exp - iat = 60`, firmado con la clave de supresión, y una plantilla de U en `bio-db` con `creada_en < T`
- **WHEN** se envía a `DELETE /plantillas/U?creadas_antes=T` de `bio-svc`
- **THEN** responde 204, `bio-db` no tiene plantillas de U y el `jti` queda en `jti_supresion`
- **AND** repetir la misma petición con el mismo token responde 401
- **AND** responden 401 sin cambiar `bio-db`: el mismo tipo de token con `sub=U` en `DELETE /plantillas/V?creadas_antes=T`, en `POST /retos`, `POST /verificaciones` o `POST /enrolamientos`; uno sin el claim `creadas_antes`; uno con `exp - iat = 61`; uno con `typ=at+jwt` o `iss=bff` firmado con la clave de supresión; uno con `typ=supresion+jwt` firmado con la clave del `bff` o con la de la aserción; y uno con `alg=none`

### Requisito: Intercambio de token solo de `admin-svc` a `auth-svc`
El `bff` DEBE exponer `POST /internal/token/intercambio` solo en la red interna y DEBE firmar un token `aud=auth-svc` únicamente cuando recibe un token interno válido con `aud=admin-svc`, `ADMIN` en `roles` y un `sid` de una sesión `ACTIVA`. El token emitido DEBE conservar `sub`, `roles`, `amr` y `sid`, llevar `act.sub = "admin-svc"`, un `jti` nuevo y un `exp` no posterior al del token recibido. Cualquier otro caso DEBE responder 401 o 403 genérico sin llamar al firmador. `auth-svc` DEBE aceptar sus endpoints `/admin/usuarios*` solo con `ADMIN` en `roles` y `act.sub = "admin-svc"` (ADR-0020, `contracts/openapi/bff-interno.yaml`).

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

### Requisito: Enrutamiento GraphQL por módulo en el `bff`
El `bff` DEBE exponer solo `POST /graphql/admin`, `POST /graphql/academico` y `POST /graphql/biblioteca`; DEBE validar cada operación contra `contracts/graphql/<módulo>.graphql` antes de emitir el token interno, y DEBE reenviar al servicio solo `query`, `variables` y `operationName` con las cabeceras de una lista blanca: `Authorization: Bearer` emitido por el `bff`, `X-Request-Id` y `Content-Type`; cualquier otra cabecera del navegador se descarta.

#### Scenario: [TOK-012] Módulo desconocido devuelve 404 sin emitir token
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA con cookie y `X-CSRF-Token` válidos
- **WHEN** llega `POST /graphql/inexistente` con una operación bien formada
- **THEN** el `bff` responde 404 con cuerpo genérico
- **AND** no emite ningún token interno ni hace ninguna llamada a `admin-svc`, `academico-svc` ni `biblioteca-svc`

#### Scenario: [TOK-013] Operación que no valida contra el SDL del módulo no llega al servicio
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA con cookie y `X-CSRF-Token` válidos
- **WHEN** llega a `POST /graphql/biblioteca` una operación que pide un campo inexistente en `contracts/graphql/biblioteca.graphql` (por ejemplo, un campo de `academico-svc`)
- **THEN** el `bff` responde un error GraphQL de validación genérico, sin eco del esquema ni sugerencias de campos
- **AND** no emite token interno ni hace ninguna llamada a `biblioteca-svc`

#### Scenario: [TOK-014] Introspección rechazada en producción en cada módulo
- **Nivel**: servicio
- **GIVEN** el `bff` arrancado en modo producción y una sesión ACTIVA válida
- **WHEN** llega a `POST /graphql/admin`, `/graphql/academico` o `/graphql/biblioteca` una operación con `__schema` o `__type`
- **THEN** el `bff` la rechaza con un error GraphQL genérico
- **AND** no hace ninguna llamada al servicio de ese módulo

#### Scenario: [TOK-015] La petición reenviada no lleva credenciales del navegador
- **Nivel**: servicio
- **GIVEN** una petición válida a `POST /graphql/academico` con cookie `__Host-sid` y `X-CSRF-Token`
- **AND** el navegador añade además `Authorization: Bearer <token-del-navegador>` y `X-User-Id: <uuid-ajeno>`
- **WHEN** el `bff` la reenvía a `academico-svc`
- **THEN** la petición recibida por `academico-svc` lleva solo cabeceras de la lista blanca: `Authorization` emitido por el `bff`, `X-Request-Id` y `Content-Type`
- **AND** su `Authorization` es un token emitido por el `bff` con `aud=academico-svc`, distinto del `Authorization` enviado por el navegador
- **AND** no contiene `X-User-Id`, `Cookie` ni `X-CSRF-Token`
- **AND** su cuerpo lleva solo `query`, `variables` y `operationName`
