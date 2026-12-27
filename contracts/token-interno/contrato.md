# Contrato: token interno por servicio (D5)

Emisor único de tokens internos: `bff`. Única excepción: el **token de supresión** que firma `auth-svc` (`typ=supresion+jwt`, `iss=auth-svc`, `aud=bio-svc`, claim `creadas_antes`, `exp - iat ≤ 60`, `jti` de un solo uso), con su propia clave y válido solo en `DELETE /plantillas/{usuario_ref}` de `bio-svc` para reintentar supresiones pendientes (ADR-0019, TOK-018). No es un token interno: ningún consumidor de esta sección lo acepta. Consumidores: `auth-svc`, `bio-svc` (solo desde `auth-svc`), `admin-svc`, `academico-svc`, `biblioteca-svc`.

## Formato

JWS compacto, cabecera:

```json
{ "alg": "ES256", "typ": "at+jwt", "kid": "<kid activo>" }
```

Claims:

| Claim | Valor | Obligatorio |
|---|---|---|
| `iss` | `https://bff.internal` | Sí |
| `sub` | UUID de `usuario.id`; o la cadena `bff` solo en la llamada a `POST /password` de `auth-svc`, donde aún no hay usuario (RFC 9068 §2.2). Cualquier otro endpoint de cualquier consumidor rechaza `sub=bff` con 401 (TOK-016) | Sí |
| `aud` | **un solo valor**: `auth-svc`, `bio-svc`, `admin-svc`, `academico-svc` o `biblioteca-svc` | Sí |
| `roles` | arreglo de `ESTUDIANTE`, `DOCENTE`, `ADMIN` (ADR-0022) | Sí (vacío en llamadas de login) |
| `act` | `{"sub": "admin-svc"}`: solo en tokens `aud=auth-svc` emitidos por intercambio (sección «Intercambio», ADR-0020) | No |
| `amr` | `["pwd","face"]` o `["pwd","otp"]` | Sí en sesión activa (o `PENDIENTE_ENROLAMIENTO`); ausente en la llamada de contraseña y en las de presesión |
| `iat`, `exp` | `exp - iat ≤ 300` | Sí |
| `jti` | UUID aleatorio | Sí |
| `sid` | hash del identificador de sesión (para auditoría) | No |

`bio-svc` recibe un token con `aud=bio-svc` emitido por el `bff` y reenviado por `auth-svc`; solo acepta peticiones que provengan de `auth-svc` en la red `net-bio`.

## Regla del emisor (TOK-017)

La función del `bff` que firma los tokens recibe el estado de la sesión o presesión y aplica esta tabla **antes** de llamar al firmador. Si el par no está permitido, lanza un error de autorización y no firma nada. La comprobación vive en el emisor y no solo en el enrutador o en la lista blanca de rutas, para que un fallo de esa lista no dé acceso a datos (cambio `primer-ingreso-y-enrolamiento`, segunda capa de `PENDIENTE_ENROLAMIENTO`).

| Estado | `aud` permitidos |
|---|---|
| Sin usuario (llamada a `POST /password`, `sub=bff`) | `auth-svc` |
| Presesión en `PENDIENTE_ROSTRO` | `auth-svc`, `bio-svc` |
| Presesión en `PENDIENTE_TOTP`, `PENDIENTE_CAMBIO_PASSWORD` o `PENDIENTE_CONFIG_TOTP` | `auth-svc` |
| `PENDIENTE_ENROLAMIENTO` | `auth-svc`, `bio-svc` |
| `ACTIVA` | todos: `auth-svc`, `bio-svc`, `admin-svc`, `academico-svc`, `biblioteca-svc` |

Nunca se firma un token con `aud` `admin-svc`, `academico-svc` o `biblioteca-svc` si la sesión no está en `ACTIVA`, ni uno con `aud=bio-svc` fuera de `PENDIENTE_ROSTRO`, `PENDIENTE_ENROLAMIENTO` y `ACTIVA` (los únicos estados con rutas que llegan a `bio-svc`).

## Intercambio y revocación a petición de `admin-svc` (ADR-0020, TOK-019 a TOK-021)

`admin-svc` no puede llamar a `auth-svc` con su token (`aud=admin-svc`). Para administrar usuarios usa dos endpoints internos del `bff` (detalle en `contracts/openapi/bff-interno.yaml`), solo en la red interna (el `edge-proxy` bloquea `/internal/*`), los dos con su token como `Authorization: Bearer`:

| Endpoint | Cuerpo | Respuesta |
|---|---|---|
| `POST /internal/token/intercambio` | `{"aud": "auth-svc"}` | 200 `{"token": "<JWS>"}` |
| `POST /internal/sesiones/revocacion` | `{"usuario_id": "<uuid>"}` | 204, idempotente; borra todas las sesiones de `user_sessions:{usuario_id}` |

Comprobaciones del `bff` en los dos, en este orden y con fallo cerrado:

1. El token recibido supera los pasos 1–6 de «Validación obligatoria» con `aud=admin-svc`; si no, 401.
2. `roles` contiene `ADMIN` y `sid` corresponde a una sesión `ACTIVA` en Redis; si no, 403.
3. Solo intercambio: el `aud` pedido es `auth-svc`; cualquier otro, 403.

El token emitido por intercambio conserva `sub`, `roles`, `amr` y `sid`; añade `act: {"sub": "admin-svc"}`; lleva `jti` nuevo y `exp` = mínimo entre el `exp` recibido y `iat + 300`. La regla del emisor (TOK-017) se aplica igual. `auth-svc` acepta sus endpoints `/admin/usuarios*` solo con `ADMIN` en `roles` y `act.sub = "admin-svc"`, y rechaza `act` en cualquier otro endpoint. Por eso los tokens con `aud=admin-svc` llevan siempre `sid`.

## JWKS

- `GET http://bff:<puerto>/internal/jwks.json`, solo en la red interna; el `edge-proxy` bloquea `/internal/*`.
- Rotación por `kid` con solapamiento: la clave nueva se publica antes de firmar con ella y la retirada sigue publicada durante al menos `exp` máximo + margen.
- Los consumidores guardan el JWKS en caché y lo vuelven a descargar solo si llega un `kid` desconocido (con límite de frecuencia).
- **Excepción `bio-svc`:** vive solo en `net-bio` y no alcanza al `bff` (D6, D10). Valida con la clave pública montada en `/run/secrets/jwt_public_key` (`JWT_PUBLIC_KEY_FILE`; PEM, puede contener varias claves durante una rotación). Mismas validaciones que el resto.

## Validación obligatoria en cada consumidor

1. `alg` en lista blanca: solo `ES256`. Rechazar `none`, `HS*` y `RS*`.
2. Firma válida con la clave del `kid`.
3. `typ` igual a `at+jwt`.
4. `iss` exacto.
5. `aud` igual al nombre del propio servicio.
6. `exp` en el futuro (tolerancia de reloj ≤ 30 s) y `exp - iat ≤ 300`.
7. Autorización por rol **y** por propiedad del recurso (`recurso.usuario_id = sub` cuando aplique).

Cualquier fallo → 401 interno, sin detalle al llamador, evento en auditoría con `correlation_id`. Nunca se acepta identidad por cabeceras (`X-User-Id`, etc.) ni por posición en la red.

## Pruebas mínimas que todo consumidor debe tener

Token válido · `aud` de otro servicio · `exp` vencido · `alg=none` · `alg=HS256` firmado con la clave pública · `kid` desconocido · `typ` distinto · rol insuficiente · recurso de otro usuario (IDOR).
