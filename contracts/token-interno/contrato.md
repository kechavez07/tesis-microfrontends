# Contrato: token interno por servicio (D5)

Emisor único: `bff`. Consumidores: `auth-svc`, `bio-svc` (solo desde `auth-svc`), `admin-svc`, `academico-svc`, `biblioteca-svc`.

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
| `roles` | arreglo de `ESTUDIANTE`, `DOCENTE`, `ADMIN`, `BIBLIOTECARIO` | Sí (vacío en llamadas de login) |
| `amr` | `["pwd","face"]` o `["pwd","otp"]` | Sí en sesión activa (o `PENDIENTE_ENROLAMIENTO`); ausente en la llamada de contraseña y en las de presesión |
| `iat`, `exp` | `exp - iat ≤ 300` | Sí |
| `jti` | UUID aleatorio | Sí |
| `sid` | hash del identificador de sesión (para auditoría) | No |

`bio-svc` recibe un token con `aud=bio-svc` emitido por el `bff` y reenviado por `auth-svc`; solo acepta peticiones que provengan de `auth-svc` en la red `net-bio`.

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
