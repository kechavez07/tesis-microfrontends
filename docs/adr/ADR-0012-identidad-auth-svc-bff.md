# ADR-0012: Identidad entre `auth-svc` y `bff` mediante aserción firmada propia

- **Estado:** Propuesto
- **Fecha:** 2026-12-01
- **Decisiones afectadas:** D1 (ningún token en el navegador), D5 (tokens internos firmados ES256), D9 (segundo factor decidido en el servidor)
- **Diagramas afectados:** 3 (secuencia del login biométrico, paso 24 y fragmento TOTP) y 5 (DFD, flujo F11 `auth-svc` → `bff` y almacén D6); indirectamente 8 (creación de la sesión ACTIVA)

## Contexto

Tras superar contraseña y rostro (o TOTP), `auth-svc` tiene que comunicar al `bff` quién se autenticó, con qué roles y con qué factores, para que el `bff` cree la sesión ACTIVA y regenere el identificador. La arquitectura deja abierto si `auth-svc` es un proveedor OIDC estándar o emite una aserción propia («Pendientes que condicionan los diagramas», a resolver antes de S2). Los diagramas 3 (paso 24: «aserción firmada `{sub, roles, amr, auth_time}`») y 5 (flujo F11: «aserción de autenticación») ya dibujan la segunda opción.

Esta decisión bloquea el primer cambio SDD de autenticación: los escenarios `AUT-001` a `AUT-004` y el contrato `contracts/openapi/bff-auth.yaml` dependen de cómo el `bff` recibe y verifica la identidad.

## Decisión

`auth-svc` firma una aserción propia que solo consume el `bff`:

- JWT **ES256**, `aud=bff`, `iss=auth-svc`.
- Claims: `sub` (UUID lógico del usuario), `roles`, `amr` (`["pwd","face"]` o `["pwd","otp"]`), `auth_time`, `iat`, `exp`, `jti`.
- Vida **≤ 60 s** (`exp - iat ≤ 60`).
- `jti` de un solo uso: el `bff` guarda el `jti` hasta su `exp` y rechaza cualquier repetición (fallo cerrado).
- El `bff` valida firma, lista blanca de `alg` (solo ES256), `iss`, `aud`, `exp` y `jti`; solo entonces crea la sesión ACTIVA (paso 25 del diagrama 3). La aserción nunca llega al navegador (D1).

**Pregunta abierta: publicación de la clave pública de `auth-svc`.** La arquitectura solo decide el JWKS interno del `bff` (`/internal/jwks.json`, que consumen los backends) y que las claves privadas viven en Docker secrets (almacén D6 del diagrama 5). No decide cómo obtiene el `bff` la clave pública de `auth-svc`. Opciones a resolver antes de aceptar este ADR: (a) `auth-svc` publica un JWKS interno propio con rotación por `kid`, igual que el `bff`; (b) la clave pública se entrega al `bff` como Docker secret o configuración. Este ADR no elige entre ellas.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| `auth-svc` como proveedor OIDC (flujo de código con PKCE, `id_token`, descubrimiento) | Queda como trabajo futuro. Solo hay un cliente (`bff`) en la misma red interna; OIDC añade redirecciones, endpoints de descubrimiento, registro de clientes y estado de autorización que la tesis no evalúa. Sería la opción si la plataforma tuviera que federarse con terceros o con un IdP institucional. |
| Respuesta JSON sin firma por la red interna | La identidad dependería solo de la red; contradice el principio de fallo cerrado de D5 y permite suplantar a `auth-svc` desde cualquier contenedor de `net-app`. |
| Reutilizar el token interno del `bff` en sentido inverso | Mezcla emisores y audiencias; el `bff` acabaría confiando en tokens con su propio `iss`. |

## Consecuencias

- `contracts/openapi/bff-auth.yaml` y el contrato `auth-svc` → `bff` describen la aserción; se escriben después de aceptar este ADR.
- `bff` necesita un almacén de `jti` consumidos con TTL (Redis, `session-store`).
- `auth-svc` necesita su propia clave privada ES256 como Docker secret (R12).
- Riesgo residual: una aserción robada dentro de la red interna sirve como máximo una vez y durante ≤ 60 s.
- Al aceptarse, se cierra el pendiente «`auth-svc` como proveedor OIDC estándar o aserción propietaria» del documento de arquitectura.
