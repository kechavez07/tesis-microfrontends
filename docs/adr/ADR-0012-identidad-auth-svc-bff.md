# ADR-0012: Identidad entre `auth-svc` y `bff` mediante aserción firmada propia

- **Estado:** Aceptado
- **Fecha:** 2026-12-01 (aceptado el 2026-12-01)
- **Decisiones afectadas:** D1 (ningún token en el navegador), D5 (tokens internos firmados ES256), D9 (segundo factor decidido en el servidor)
- **Diagramas afectados:** 3 (secuencia del login biométrico, paso 24 y fragmento TOTP) y 5 (DFD, flujo F11 `auth-svc` → `bff` y almacén D6); indirectamente 8 (creación de la sesión ACTIVA)

## Contexto

Tras superar contraseña y rostro (o TOTP), `auth-svc` tiene que comunicar al `bff` quién se autenticó, con qué roles y con qué factores, para que el `bff` cree la sesión ACTIVA y regenere el identificador. La arquitectura deja abierto si `auth-svc` es un proveedor OIDC estándar o emite una aserción propia («Pendientes que condicionan los diagramas», a resolver antes de S2). Los diagramas 3 (paso 24: «aserción firmada `{sub, roles, amr, auth_time}`») y 5 (flujo F11: «aserción de autenticación») ya dibujan la segunda opción.

Esta decisión bloquea el primer cambio SDD de autenticación: los escenarios `AUT-001` a `AUT-004` y el contrato `contracts/openapi/bff-auth.yaml` dependen de cómo el `bff` recibe y verifica la identidad.

## Decisión

`auth-svc` firma una aserción propia que solo consume el `bff`:

- JWT **ES256**, cabecera `typ=auth-assertion+jwt`, `aud=bff`, `iss=auth-svc`.
- Claims: `sub` (UUID lógico del usuario), `roles`, `amr` (`["pwd","face"]` o `["pwd","otp"]`), `auth_time`, `iat`, `exp`, `jti`.
- Vida **≤ 60 s** (`exp - iat ≤ 60`).
- La aserción nunca llega al navegador (D1).

### Tipo propio de la aserción

La cabecera `typ` de la aserción es `auth-assertion+jwt`, distinta de `at+jwt` que usan los tokens internos (D5, `contracts/token-interno/contrato.md`). El `bff` rechaza cualquier aserción cuyo `typ` no sea exactamente `auth-assertion+jwt`, y los backends ya rechazan todo lo que no sea `at+jwt`. Así una aserción no puede presentarse como token interno ni un token interno como aserción, aunque ambos sean ES256.

### Validación en el `bff` (en este orden, fallo cerrado)

1. Firma con la clave pública de `auth-svc` y lista blanca de `alg` (solo `ES256`).
2. `typ` = `auth-assertion+jwt`.
3. `iss` = `auth-svc`, `aud` = `bff`, `exp` vigente y `exp - iat ≤ 60`.
4. `amr` contiene los dos factores: `pwd` y además `face` u `otp`. Cualquier otro `amr` (un solo factor, vacío, valores desconocidos) se rechaza.
5. Consumo atómico del `jti` en Redis (`session-store`): `SET jti:<jti> 1 NX EX <exp - ahora>`. Si `SET NX` no escribe, el `jti` ya se consumió y la aserción se rechaza como repetición. El `jti` se consume solo después de validar firma y claims, para que una aserción inválida no pueda gastar el `jti` de una legítima.

Solo si los cinco pasos pasan, el `bff` crea la sesión ACTIVA con identificador regenerado (paso 25 del diagrama 3). Cualquier fallo devuelve un error genérico al cliente, sin indicar qué comprobación falló (R14), y se registra con `correlation_id` sin incluir la aserción (R11).

### Distribución de la clave pública de `auth-svc` (pregunta abierta resuelta)

Se elige la **opción (b): Docker secrets**, con el mismo patrón que `jwt_public_key` de `bio-svc`:

| Secreto | Contenido | Montado en |
|---|---|---|
| `auth_assertion_signing_key` | Clave privada ES256 de la aserción | solo `auth-svc` |
| `auth_assertion_public_key` | Clave pública correspondiente | solo `bff` |

Ambos servicios no arrancan si falta su secreto (R12).

**Rotación manual declarada:** se regeneran ambos secretos con `infra/secrets/generar.sh` y se reinician `auth-svc` y `bff` juntos. No hay `kid` ni periodo de solapamiento entre claves. Se acepta como limitación: una aserción vive ≤ 60 s, así que la rotación solo afecta a los logins que estén en curso en ese instante, que fallan de forma cerrada y el usuario repite.

Los cambios en `infra/secrets/generar.sh` y en los archivos de Compose para generar y montar estos secretos los hace el rol `infra` en un PR separado (PR B).

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| `auth-svc` como proveedor OIDC (flujo de código con PKCE, `id_token`, descubrimiento) | Queda como trabajo futuro. Solo hay un cliente (`bff`) en la misma red interna; OIDC añade redirecciones, endpoints de descubrimiento, registro de clientes y estado de autorización que la tesis no evalúa. Sería la opción si la plataforma tuviera que federarse con terceros o con un IdP institucional. |
| Respuesta JSON sin firma por la red interna | La identidad dependería solo de la red; contradice el principio de fallo cerrado de D5 y permite suplantar a `auth-svc` desde cualquier contenedor de `net-app`. |
| `auth-svc` publica un JWKS interno propio con rotación por `kid` (opción (a) de la pregunta abierta) | Queda como trabajo futuro. Exige un endpoint más en `auth-svc`, caché y refresco de JWKS en el `bff` y gestión de `kid`, para un único consumidor y una aserción de ≤ 60 s. El beneficio (rotación sin corte) no compensa en la tesis; sería la opción si aparecieran más consumidores de la aserción o si la rotación sin interrupción pasara a ser requisito. |
| Reutilizar el token interno del `bff` en sentido inverso | Mezcla emisores y audiencias; el `bff` acabaría confiando en tokens con su propio `iss`. |

## Consecuencias

- `contracts/openapi/bff-auth.yaml` y el contrato `auth-svc` → `bff` describen la aserción; se escriben después de aceptar este ADR.
- `bff` consume los `jti` en Redis (`session-store`) con claves `jti:<jti>` y TTL hasta `exp`.
- Nuevos Docker secrets `auth_assertion_signing_key` (`auth-svc`) y `auth_assertion_public_key` (`bff`), a cargo del rol `infra` (PR B).
- La rotación de la clave de la aserción interrumpe los logins en curso durante el reinicio conjunto de `auth-svc` y `bff`.
- Riesgo residual: una aserción robada dentro de la red interna sirve como máximo una vez y durante ≤ 60 s.
- Se cierra el pendiente «`auth-svc` como proveedor OIDC estándar o aserción propietaria» del documento de arquitectura, que ahora remite a este ADR.
