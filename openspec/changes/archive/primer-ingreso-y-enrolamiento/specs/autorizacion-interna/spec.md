# autorizacion-interna — Delta del cambio `primer-ingreso-y-enrolamiento`

Fuente: issue #82 (segunda capa de defensa de la opción A y corrección del 5-dic sobre el fallo al revocar), decisión D5 (R4), ADR-0019, `contracts/token-interno/contrato.md` («Regla del emisor» y token de supresión) y `contracts/openapi/auth-bio.yaml` 0.2.0.

La lista blanca del `bff` ([SES-016]) ya impide que una sesión en `PENDIENTE_ENROLAMIENTO` llegue a `/graphql/*`. Este requisito es la segunda capa: aunque la lista blanca fallara, el `bff` no tendría token con el que llamar a un servicio de dominio, y el servicio respondería 401 por falta de token válido.

## ADDED Requirements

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
- **AND** responden 401 sin cambiar `bio-db`: el mismo tipo de token con `sub=U` en `DELETE /plantillas/V?creadas_antes=T`, en `POST /retos`, `POST /verificaciones` o `POST /enrolamientos`; uno con `exp - iat = 61`; uno con `typ=at+jwt` o `iss=bff` firmado con la clave de supresión; uno con `typ=supresion+jwt` firmado con la clave del `bff` o con la de la aserción; y uno con `alg=none`
