# Diseño: huecos de especificación de la tabla del PR 2

La identidad entre `auth-svc` y `bff` está decidida en ADR-0012. Este diseño fija lo que hace cada pieza para el logout, el reto de enrolamiento y el límite de intentos, y por qué se descarta el límite por IP.

## Servicios afectados

| Pieza | Qué cambia |
|---|---|
| `services/bff` | Implementa `bff-auth.yaml`. Guarda `sesion_ref` en `presess:*` y `sess:*` (nunca lo envía al navegador). Logout en el orden de SES-012/SES-013. Llama a `GET /perfil` al activar la sesión y guarda `nombre` en `sess:*`. Emite `sub=bff` solo para `POST /password`. Envía `X-Token-Bio` (`aud=bio-svc`) en las rutas `/face/*`. |
| `services/auth-svc` | Implementa `auth-svc.yaml`. Crea la fila `sesion` en `POST /password` y devuelve `sesion_ref`. Registra la revocación. Cuenta los TOTP fallidos por presesión y por cuenta. Comprueba `amr` y consentimiento antes del reto de enrolamiento. Guarda si el usuario tiene plantilla activa, para decidir `siguiente_factor` sin llamar a `bio-svc`. Acepta `sub=bff` solo en `/password`. |
| `services/bio-svc` | Implementa `auth-bio.yaml`. `reto_liveness.proposito` y consumo atómico filtrado por propósito, usuario y sesión. |
| `apps/mf-sso`, `apps/shell` | Consumen `bff-auth.yaml`. `shell.logout()` llama a `POST /bff/auth/logout` y publica `session:ended` aunque reciba 401 (SES-009, SES-010). |
| `admin-svc`, `academico-svc`, `biblioteca-svc` | Rechazan `sub=bff` (TOK-016); con la validación de `sub` como UUID ya basta. |

## Flujos

### Identificador de sesión compartido (`sesion_ref`)

1. `POST /password` correcto → `auth-svc` inserta `sesion {id, usuario_id, estado: PENDIENTE_ROSTRO|PENDIENTE_TOTP, ip, creada_en}` y devuelve `sesion_ref = sesion.id`.
2. El `bff` crea `presess:{presid_hash} = {usuario_ref, sesion_ref, siguiente_factor, fallos_totp?, creada_en}`. Los retos de login se ligan a `sesion_ref`, que equivale a `presesion_ref` del diagrama 6.
3. Segundo factor correcto → `auth-svc` pasa la fila a `ACTIVA` con su `amr` y devuelve la aserción (ADR-0012). El `bff` la valida, regenera el identificador (SES-003) y crea `sess:{sid_hash}` con el mismo `sesion_ref`.
4. Logout → `POST /sesiones/{sesion_ref}/revocacion`.

Así `auth-svc` es el único que escribe `sesion` (R10) y no hace falta otra claim en la aserción (ADR-0012 sigue igual). `sesion.sid_hash` queda nulo: el `bff` no comparte el `sid` con nadie. **`sesion_ref` nunca sale hacia el navegador (D1)**: lo dice `auth-svc.yaml`, y ningún esquema de `bff-auth.yaml` tiene una propiedad con ese nombre.

### Logout (hueco a)

```
mf-* → shell.logout() → POST /bff/auth/logout (cookie + X-CSRF-Token)
bff: Origin + CSRF ──fallo──▶ 403, sesión intacta (SES-014)
bff: DEL sess:{sid_hash}; SREM user_sessions:{U} sid_hash; Set-Cookie __Host-sid=; Max-Age=0
bff → auth-svc: POST /sesiones/{sesion_ref}/revocacion {motivo: LOGOUT} (token aud=auth-svc, sub=U)
auth-svc → auth-db: estado=REVOCADA, revocada_en=now(), motivo_revocacion=LOGOUT (idempotente)
bff → navegador: 204 (también si auth-svc falla; se registra el error, SES-013)
shell → BroadcastChannel('auth'): session:ended {reason: logout} (SES-009)
```

Se borra primero en Redis porque es lo que corta el acceso. El registro en `auth-db` es auditoría: si falla, la sesión ya no sirve y el riesgo es solo un `revocada_en` ausente (tabla de riesgos).

### Reto de enrolamiento (hueco b)

`POST /bff/auth/face/enroll/challenge` (sesión `ACTIVA` o `PENDIENTE_ENROLAMIENTO`, CSRF) → el `bff` comprueba que `amr` incluye `pwd` y `otp` → `auth-svc POST /face/enroll/challenge` vuelve a comprobar `amr` (en el token) y el consentimiento vigente → `bio-svc POST /retos {proposito: ENROLAMIENTO}`. Después, `POST /bff/auth/face/enroll` (multipart) → `auth-svc POST /face/enroll` → `bio-svc POST /enrolamientos`, que solo consume retos `ENROLAMIENTO`. `/verificaciones` solo consume retos `LOGIN` (BIO-022).

### TOTP desde `PENDIENTE_ROSTRO`

`POST /bff/auth/totp` se acepta en `PENDIENTE_TOTP` y en `PENDIENTE_ROSTRO`: así el usuario elige la alternativa (transición PENDIENTE_ROSTRO → PENDIENTE_TOTP del diagrama 8) sin una ruta más. No debilita el login: TOTP es un segundo factor igual de válido (D9) y tiene sus propios límites (AUT-011, AUT-012).

### Límite de intentos de TOTP (AUT-011, AUT-012)

- Por presesión: `auth-svc` cuenta los fallos por `sesion_ref`. Al quinto responde `presesion_terminada = true` y el `bff` borra `presess:*` y expira `__Host-presid`.
- Por cuenta: `estado_bloqueo.fallos_totp`. Al quinto acumulado la cuenta queda bloqueada 15 min, igual que con 5 fallos de contraseña (alcance funcional, «Bloqueos»). Un TOTP correcto pone el contador a 0. Sin este contador, quien conoce la contraseña abriría presesiones nuevas sin límite.
- El instrumento de bloqueo de cuenta (columna `bloqueado_hasta` propia o compartida con el bloqueo por contraseña) lo fija #82 junto con el bloqueo por contraseña. Este cambio solo exige el comportamiento observable.

## `PENDIENTE_ENROLAMIENTO` (nota para #82)

Tras contraseña + TOTP, un usuario sin plantilla (primer ingreso o tras revocar el consentimiento) no debe quedar en `ACTIVA` con acceso completo si el enrolamiento es obligatorio (alcance funcional, decisión del 3-dic). Este cambio no cierra esa puerta:

- `bff-auth.yaml` incluye `estado: ACTIVA | PENDIENTE_ENROLAMIENTO` en `GET /bff/session`, y `POST /bff/auth/face/enroll/challenge` y `/face/enroll` aceptan ese estado (BIO-023).
- `auth-svc.yaml` devuelve `enrolamiento_requerido` en `GET /perfil`; el `bff` ya llama a `/perfil` al activar la sesión, así que basta con que #82 use ese dato.
- `contracts/token-interno/contrato.md` admite `amr` en `PENDIENTE_ENROLAMIENTO`.

Lo que cierra #82, y no este cambio: el enrolamiento obligatorio, que ADR-0016 decide (modifica D10/R8 y la alternativa TOTP de D9); qué rutas exactas permite el estado (condiciones/consentimiento, enrolamiento, `GET /bff/session`, logout) y qué responde el resto (`/graphql/*`, propuesta: 403, no 401, para no disparar `session:ended`); el valor en el enum `sesion.estado` de `auth-db`; la transición a `ACTIVA` al enrolar; y los escenarios. Hasta entonces el `bff` solo emite `ACTIVA`.

## Límite por IP: descartado

**Decisión.** No se añade límite de peticiones por IP en el `bff` ni en `edge-proxy` para `/bff/auth/*`.

**Por qué.**
1. **No distingue a los usuarios en el entorno de la tesis.** Se evalúa en local (ADR-0014): todo el tráfico llega a `edge-proxy` desde la pasarela de Docker, con una sola IP. Lo mismo pasa detrás del NAT de una red universitaria. Un límite por IP o frena las pruebas de carga (k6) y de aceptación (Playwright), o se pone tan alto que no protege.
2. **El borde no lo soporta sin cambiar la imagen.** `caddy:2` no trae un módulo de rate limiting; añadirlo exige una imagen propia (`xcaddy`), algo que no compensa para un control que no se puede medir en el entorno de evaluación.
3. **Las amenazas que cubriría ya tienen controles por cuenta**, que no dependen de la IP:
   - Contraseña: bloqueo por cuenta (`fallos_password`, 5 → 15 min, #82) y coste de Argon2id, con respuesta uniforme (AUT-004).
   - TOTP: límite por presesión y por cuenta (AUT-011, AUT-012, este cambio).
   - Rostro: 5 fallos → 30 s y 50 → solo TOTP (D11), más el límite de tamaño de `multipart`.

**Riesgo residual (va a la tabla STRIDE de P4 y a Limitaciones).** El *password spraying* (una contraseña probada contra muchas cuentas) no lo frena un bloqueo por cuenta, y nada limita el coste de CPU de Argon2id por peticiones anónimas. **Trabajo futuro:** límite por IP en el borde con un módulo de rate limiting cuando haya despliegue con IPs reales (el VPS de ADR-0014), con `trusted_proxies` explícito para no fiarse de `X-Forwarded-For` del cliente.

## Contratos

| Contrato | Estado tras el cambio |
|---|---|
| `contracts/openapi/bff-auth.yaml` | Nuevo. Navegador ↔ `bff`. |
| `contracts/openapi/auth-svc.yaml` | Nuevo. `bff` → `auth-svc`, incluida la aserción de ADR-0012 y `sesion_ref`. |
| `contracts/openapi/auth-bio.yaml` | Nuevo. `auth-svc` → `bio-svc`, reto con `proposito`. |
| `contracts/token-interno/contrato.md` | `sub=bff` solo en `POST /password`; `amr` ausente en contraseña y presesión. |
| `contracts/README.md` | Tabla actualizada. |
| `contracts/shell-api.md` | Sin cambios: `getSession()` ya devuelve `{usuarioId, nombre, roles}` y `logout()` ya llama a `POST /bff/auth/logout`. |

Pact: `bff-auth-svc` (consumidor `bff`) y `auth-svc-bio-svc` (consumidor `auth-svc`) se generan con las pruebas de #64 y #69.

## Cambios de modelo de datos que implica (diagrama 6)

| Almacén | Cambio |
|---|---|
| `auth-db.sesion` | Se crea en el paso de contraseña (estado pendiente); `sid_hash` queda nulo; `PENDIENTE_ENROLAMIENTO` se añade al enum en #82. |
| `auth-db.estado_bloqueo` | `fallos_totp` (INT) y el bloqueo de cuenta de 15 min (con #82). Dato propio de «tiene plantilla activa» para `siguiente_factor` (p. ej. `rostro_enrolado` BOOLEAN). |
| `bio-db.reto_liveness` | `proposito` ENUM(LOGIN, ENROLAMIENTO); `presesion_ref` pasa a ser la `sesion_ref` (presesión o sesión). |
| Redis `presess:*` | `+ sesion_ref`. |
| Redis `sess:*` | `+ sesion_ref`, `+ nombre`. |

Todas las migraciones son de expansión y compatibles hacia atrás (R13).

## Diagramas afectados

- **3** (login): paso 7 devuelve `sesion_ref`; fragmento TOTP también desde `PENDIENTE_ROSTRO`; TOTP con límite por presesión y por cuenta.
- **4** (fragmento logout, diagrama 04b): sustituir «pendiente: #36» por el flujo de este diseño.
- **5** (DFD/STRIDE): fila P4, «límite por IP en el `bff`: pendiente (#36)» → «descartado (cambio `huecos-spec-tabla-pr2`); riesgo residual: *password spraying*»; añadir el límite de TOTP.
- **6** (modelo de datos): los cambios de la tabla anterior.
- **7 / 7a** (enrolamiento): paso 4 → `POST /bff/auth/face/enroll/challenge`, reto con `proposito = ENROLAMIENTO`, consentimiento comprobado en `auth-svc`; quitar «pendiente: #36».
- **8** (ciclo de sesión): PENDIENTE_ROSTRO también permite `/bff/auth/totp`; transición «5 TOTP fallidos» → ANÓNIMO; estado reservado `PENDIENTE_ENROLAMIENTO` (lo define #82).

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| `auth-svc` caído durante el logout deja la sesión sin `revocada_en` | Redis ya está borrado (el acceso se corta igual). El `bff` registra el error con `correlation_id` y `sesion_ref`. Una reconciliación periódica de filas `ACTIVA` sin `sess:*` queda como mejora, fuera de la tesis. |
| `sesion_ref` se filtra al navegador | No existe en ningún esquema de `bff-auth.yaml` (`additionalProperties: false`); el revisor de seguridad lo comprueba en #64. |
| Un token con `sub=bff` abre algo más que la contraseña | TOK-016 en `auth-svc` y en los tres servicios de dominio; `bio-svc` exige `sub = usuario_ref`. |
| Un nonce de enrolamiento se usa para iniciar sesión | Consumo atómico filtrado por `proposito` (BIO-022). |
| Fuerza bruta de TOTP con la contraseña conocida | AUT-011 y AUT-012. |
| Bloqueo de 15 min usado para bloquear a otro usuario | Exige conocer su contraseña; aceptado, igual que el bloqueo por contraseña. |
| `enrolamiento_requerido` y `nombre` de `GET /perfil` no van firmados | Son datos de presentación o restricciones adicionales; la identidad y los factores vienen solo de la aserción firmada. La red `net-app` no publica puertos (R5). |
| *Password spraying* sin límite por IP | Riesgo residual declarado (sección «Límite por IP: descartado»). |
