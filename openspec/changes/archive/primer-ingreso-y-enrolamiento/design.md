# Diseño: primer ingreso, bloqueo por contraseña y enrolamiento obligatorio

Implementa la opción A del issue #82 sobre ADR-0016 y sobre los contratos de #36 (`huecos-spec-tabla-pr2`), sin modificar nada fusionado: solo deltas aditivos.

## Servicios afectados

| Pieza | Qué cambia |
|---|---|
| `services/bff` | Rutas nuevas de `bff-auth.yaml` 0.2.0. Estados de presesión `PENDIENTE_CAMBIO_PASSWORD` y `PENDIENTE_CONFIG_TOTP` con su guarda de ruta. Sesión en `PENDIENTE_ENROLAMIENTO` cuando `GET /perfil` dice `enrolamiento_requerido`, con TTL absoluto de 15 min. Lista blanca con fallo cerrado. Emisor de tokens que exige `ACTIVA` para los servicios de dominio. Paso a `ACTIVA` con regeneración del `sid` y del CSRF al enrolar. Revocación del consentimiento con borrado de todas las `sess:*` del usuario. |
| `services/auth-svc` | Rutas nuevas de `auth-svc.yaml` 0.2.0. Bloqueo de cuenta por contraseña. `siguiente_factor` con `CAMBIO_PASSWORD` y `CONFIGURAR_TOTP`. Política de la contraseña nueva. Secreto TOTP provisional y su confirmación. Fila `sesion` en `PENDIENTE_ENROLAMIENTO`. Condiciones versionadas y consentimiento. Revocación con supresión en `bio-svc` y reintento periódico de la supresión pendiente con token de supresión propio (ADR-0019). Consentimiento vigente comprobado antes de llamar a `bio-svc` en el login facial. Comando `crear_admin`. |
| `services/bio-svc` | `DELETE /plantillas/{usuario_ref}` acepta además el token de supresión de `auth-svc` (`auth-bio.yaml` 0.2.0, ADR-0019): validador propio, ruta y `sub` comprobados, `jti` de un solo uso en `bio-db.jti_supresion`. |
| `apps/mf-sso` | Pantallas de cambio de contraseña, configuración de TOTP (QR a partir de `otpauth_uri`, generado en el navegador sin servicios externos, R15), condiciones (solo «Aceptar» o «Cerrar sesión») y registro del rostro en `PENDIENTE_ENROLAMIENTO`. |
| `apps/shell` | No monta MFE con `estado = PENDIENTE_ENROLAMIENTO` y redirige a `/sso`. «Mi cuenta» con la revocación del consentimiento (`alcance-funcional.md`, sección 2). |
| `infra` | Ninguno en este cambio. Los Docker secrets `admin_password_inicial` (`ADMIN_PASSWORD_INICIAL_FILE` en `auth-svc`), `auth_supresion_signing_key` (`auth-svc`) y `auth_supresion_public_key` (`bio-svc`, `SUPRESION_PUBLIC_KEY_FILE`) los crea #86. |

## Estados

| Estado | Cookie | Rutas permitidas | Almacén y TTL |
|---|---|---|---|
| `PENDIENTE_CAMBIO_PASSWORD` | `__Host-presid` | `POST /bff/auth/password/cambio` | `presess:*`, 300 s desde la contraseña |
| `PENDIENTE_CONFIG_TOTP` | `__Host-presid` | `POST /bff/auth/totp/configuracion`, `POST /bff/auth/totp/configuracion/confirmacion` | `presess:*`, los mismos 300 s (no se renuevan) |
| `PENDIENTE_ENROLAMIENTO` | `__Host-sid` | `GET /bff/session`, `POST /bff/auth/logout`, `GET /bff/auth/condiciones`, `POST /bff/auth/condiciones/aceptacion`, `POST /bff/auth/face/enroll/challenge`, `POST /bff/auth/face/enroll` | `sess:*`, 15 min absolutos desde su creación |
| `ACTIVA` | `__Host-sid` | Todo lo de antes salvo `condiciones`: `/graphql/*`, «Mi cuenta», reenrolamiento | `sess:*`, 15 min de inactividad, 8 h absolutas |

Los tres primeros valores se añaden al enum `sesion.estado` de `auth-db` (migración de expansión, R13).

## Flujos

### Decisión de `siguiente_factor` en `POST /password` (`auth-svc`)

```
cuenta bloqueada (cuenta_bloqueada_hasta > now)   → 401 uniforme (AUT-004, AUT-013)
credencial_password.debe_cambiar                  → CAMBIO_PASSWORD
factor_totp sin activar                           → CONFIGURAR_TOTP
sin plantilla activa o biometría deshabilitada    → TOTP (AUT-003)
en otro caso                                      → FACE
```

La rama `CONFIGURAR_TOTP` también cubre un primer ingreso interrumpido: si la presesión caduca (300 s) después de cambiar la contraseña, el siguiente login con la contraseña nueva va directo a configurar TOTP.

### Primer ingreso

```
mf-sso → POST /bff/auth/password {email, temporal}
  auth-svc: sesion{PENDIENTE_CAMBIO_PASSWORD} → bff: presess, Set-Cookie __Host-presid      (AUT-015)
mf-sso → POST /bff/auth/password/cambio {password_actual, password_nueva}
  auth-svc: verifica actual (Argon2id; si falla, fallos_password++), política, nuevo hash,
            debe_cambiar=false, sesion→PENDIENTE_CONFIG_TOTP → {siguiente_factor: CONFIGURAR_TOTP}  (AUT-016..018)
mf-sso → POST /bff/auth/totp/configuracion
  auth-svc: secreto aleatorio de 160 bits, cifrado con totp_key, factor_totp.activado_en = NULL
            → {otpauth_uri} (no-store; nunca en logs)                                       (AUT-020)
mf-sso → POST /bff/auth/totp/configuracion/confirmacion {codigo}
  auth-svc: código válido del secreto provisional → activado_en=now, ultimo_paso_usado,
            sesion→PENDIENTE_ENROLAMIENTO amr={pwd,otp} → aserción (ADR-0012)
  bff: valida la aserción, GET /perfil (enrolamiento_requerido=true), regenera id (SES-003),
       sess:{sid_hash}{estado: PENDIENTE_ENROLAMIENTO, expira_absoluta: now+15 min},
       SADD user_sessions:{U} sid_hash
       → 204, Set-Cookie __Host-sid, __Host-presid=; Max-Age=0                              (AUT-021)
shell → GET /bff/session → estado PENDIENTE_ENROLAMIENTO → redirige a /sso                  (FE-008)
mf-sso → GET /bff/auth/condiciones → {version, texto}
mf-sso → POST /bff/auth/condiciones/aceptacion {version}                                    (BIO-024)
mf-sso → POST /bff/auth/face/enroll/challenge → POST /bff/auth/face/enroll (multipart)     (BIO-023, BIO-012)
  auth-svc: plantilla activada → rostro_enrolado=true, sesion→ACTIVA
  bff: regenera sid y csrf, sess{estado: ACTIVA}; en user_sessions:{U}, SREM sid_hash anterior
       y SADD el nuevo (en la misma transacción MULTI) → 201 con Set-Cookie __Host-sid             (SES-018)
```

La confirmación del TOTP usa una ruta propia y no `POST /bff/auth/totp` para que la ruta del login no tenga que distinguir entre un secreto activo y uno provisional ([AUT-019]).

### Login de un usuario sin rostro registrado (tras revocar)

`POST /password` → `TOTP` ([AUT-003]) → `POST /bff/auth/totp` válido → `auth-svc` deja la fila en `PENDIENTE_ENROLAMIENTO` y `GET /perfil` responde `enrolamiento_requerido = true` → el `bff` crea la sesión en `PENDIENTE_ENROLAMIENTO` ([AUT-023]). Después sigue igual que el primer ingreso desde las condiciones.

`enrolamiento_requerido = true` si el usuario no tiene `rostro_enrolado` o no tiene consentimiento vigente (último `consentimiento_biometrico` con `revocado_en` nulo). `biometria_deshabilitada` no cuenta (fuera de alcance, reenrolamiento por Administración).

### Las dos capas de `PENDIENTE_ENROLAMIENTO`

1. **Lista blanca en el `bff`** ([SES-015], [SES-016]). Un *guard* global que se ejecuta antes que cualquier manejador. Si la sesión está en `PENDIENTE_ENROLAMIENTO` y el par `(método, ruta)` no está en la lista de la tabla «Estados», responde 403 `prohibido`. La lista es explícita (nunca un prefijo como `/bff/auth/*`), y una ruta nueva queda denegada hasta que alguien la añada a propósito.
2. **Emisor de tokens** ([TOK-017]). La función que firma los tokens internos recibe la sesión y rechaza `aud ∈ {admin-svc, academico-svc, biblioteca-svc}` si `estado ≠ ACTIVA`, y `aud = bio-svc` si el estado no es `PENDIENTE_ROSTRO`, `PENDIENTE_ENROLAMIENTO` ni `ACTIVA` (tabla en `contracts/token-interno/contrato.md`). Aunque la capa 1 fallara, el servicio de dominio recibiría la petición sin token válido y respondería 401 (R4).

Se responde 403 y no 401 porque el shell trata un 401 como fin de sesión (`contracts/shell-api.md`) y la sesión sigue siendo válida.

### Bloqueo de la cuenta (contraseña y TOTP)

- `estado_bloqueo.fallos_password` (ya existe en el diagrama 6) se incrementa en cada contraseña incorrecta de una cuenta existente, también en `POST /password/cambio` ([AUT-018]). Al quinto: `cuenta_bloqueada_hasta = now() + 15 min`, `intento_autenticacion` con `resultado = BLOQUEADO`.
- `estado_bloqueo.cuenta_bloqueada_hasta` (TIMESTAMPTZ NULL, nueva) es el instrumento que #36 dejó pendiente. La comparten el bloqueo por contraseña ([AUT-013]) y el de TOTP ([AUT-012]). Es una columna distinta del `bloqueado_hasta` del bloqueo facial de 30 s ([BIO-009]), para que un bloqueo facial no impida el paso de contraseña ni al revés.
- Durante el bloqueo, `POST /password` ejecuta igualmente Argon2id (contra el hash real) y responde el 401 uniforme. Un acierto fuera del bloqueo pone `fallos_password = 0`.
- Una cuenta inexistente no tiene contador: su respuesta ya es la uniforme ([AUT-004], [AUT-005]).
- Esto **no** es `CUENTA_BLOQUEADA` del diagrama 8 (que exige al Administrador). Mandan el issue y `alcance-funcional.md` (sección 1, «Bloqueos»: 5 fallos de contraseña → 15 min). Ningún ADR lo contradice: D11 solo habla del factor facial. El diagrama 8 se corrige en la tarea 12.

### Política de la contraseña nueva

Entre 12 y 256 caracteres y distinta de la actual ([AUT-017]). Sin reglas de composición, como recomienda NIST SP 800-63B. Se aplica en `auth-svc`; `mf-sso` solo avisa.

### Revocación del consentimiento («Mi cuenta»)

Corrección aprobada el 5-dic en #82: si `bio-svc` falla, la revocación no responde 503 ni espera a que el usuario reintente.

```
shell (Mi cuenta) → POST /bff/auth/consentimiento/revocacion (ACTIVA, CSRF)
bff → auth-svc POST /consentimiento/revocacion {sesion_ref, ip} (X-Token-Bio)
auth-svc tx1: revocado_en=now (si es nulo), rostro_enrolado=false,
              todas las sesion de U → REVOCADA (REVOCACION_CONSENTIMIENTO),
              auditoría REVOCACION_CONSENTIMIENTO
auth-svc → bio-svc DELETE /plantillas/{U}?creadas_antes=<revocado_en>   (un intento, timeout corto)
  ├─ 204   → tx2: suprimida_en=now, auditoría SUPRESION_PLANTILLA                 (BIO-025)
  └─ fallo → suprimida_en queda nulo: supresión pendiente                          (BIO-026)
auth-svc → 204 (en los dos casos)
bff: DEL todas las sess:* de user_sessions:{U}, Set-Cookie __Host-sid=; Max-Age=0 → 204
```

- **En el acto** (tx1, antes de llamar a `bio-svc`): el consentimiento queda revocado y todas las sesiones de U se cierran. El navegador recibe 204 tanto si la supresión se confirmó como si quedó pendiente: para el usuario la revocación está hecha y la supresión es responsabilidad del sistema. Cerrar las sesiones ya no espera a la supresión porque el usuario no tiene que reintentar.
- **La plantilla deja de usarse en el acto.** `auth-svc` comprueba que el consentimiento está vigente **antes** de llamar a `bio-svc` en `POST /face/challenge` y `POST /face/verify`; si no lo está, responde 403 sin llamar a `bio-svc` y sin contar un fallo facial ([BIO-028]). Cubre una presesión en `PENDIENTE_ROSTRO` creada antes de revocar; las presesiones nuevas ya reciben `siguiente_factor = TOTP` porque `rostro_enrolado = false`.
- **Reintento sin intervención del usuario** ([BIO-027]). `auth-svc` ejecuta una tarea periódica cada `SUPRESION_REINTENTO_S` (60 s por defecto) que busca `consentimiento_biometrico` con `revocado_en` no nulo y `suprimida_en` nulo y llama a `DELETE /plantillas/{U}`. Al confirmar, pone `suprimida_en` y audita `SUPRESION_PLANTILLA`. Es idempotente (`bio-svc` responde 204 aunque no quede plantilla) y segura con varias réplicas (`SELECT … FOR UPDATE SKIP LOCKED`). No hay número máximo de intentos (D10, LOPDP); cada fallo se registra con su `correlation_id`. Credencial ante `bio-svc`: ver «Pendiente de decisión».
- **Sin reto de enrolamiento con una supresión pendiente** ([BIO-026]). `POST /face/enroll/challenge` vuelve a intentar la supresión con el `X-Token-Bio` de la petición; si falla, responde 503 y no pide el reto. Así no puede existir una plantilla nueva mientras la anterior siga sin suprimir.
- **Índice `user_sessions:{U}`.** Contiene toda `sess:*` de U, también las de `PENDIENTE_ENROLAMIENTO`, y se actualiza en cada regeneración del `sid` (al confirmar el primer TOTP y al enrolar). Así, la revocación borra también una sesión de U que esté a medio enrolar en otro dispositivo ([BIO-025]).
- La revocación es idempotente: repetirla no cambia el `revocado_en` original. `POST /bff/auth/consentimiento/revocacion` no está en la lista blanca de `PENDIENTE_ENROLAMIENTO`.

### Credencial de la tarea de reintento ante `bio-svc` (ADR-0019)

La tarea de reintento no tiene una petición del usuario detrás ni, por tanto, un token del `bff`. `auth-svc` firma para cada intento un **token de supresión** con una clave propia (no la de la aserción):

```
auth-svc (tarea) → bio-svc DELETE /plantillas/{U}?creadas_antes=<revocado_en>
  Authorization: Bearer <ES256, typ=supresion+jwt, iss=auth-svc, aud=bio-svc, sub=U, creadas_antes, exp-iat ≤ 60, jti>
bio-svc: valida alg, firma (auth_supresion_public_key), typ, iss, aud, exp, ruta = DELETE /plantillas/{sub},
         claim creadas_antes = parámetro; en una transacción: INSERT jti_supresion(jti, expira_en)
         + DELETE plantilla_biometrica WHERE usuario_ref = U AND creada_en < creadas_antes → 204
         jti repetido, otra ruta u otro sub → 401                                              (TOK-018)
```

- **Borrado acotado a la revocación** ([BIO-029]). Todo `DELETE /plantillas/{U}` lleva `creadas_antes = revocado_en` y solo borra plantillas con `creada_en` anterior. Un reintento que llega tarde (en curso mientras el usuario vuelve a dar su consentimiento y se enrola) no puede borrar la plantilla nueva. Se descartó serializar el reintento con el reto de enrolamiento: exigiría un bloqueo compartido entre `auth-svc` y `bio-svc` (ADR-0019).
- Un token nuevo por intento; nunca se guarda ni se registra (R11).
- Los Docker secrets `auth_supresion_signing_key` (`auth-svc`) y `auth_supresion_public_key` (`bio-svc`) los crea #86; sin ellos el servicio no arranca (R12).
- La revocación y el reto de enrolamiento siguen usando el `X-Token-Bio` del `bff`: el token de supresión solo lo usa la tarea.

### Primer administrador

`python -m auth_svc.crear_admin --email <correo>` dentro del contenedor de `auth-svc` (o como `docker compose run --rm auth-svc …`). Lee la contraseña de `ADMIN_PASSWORD_INICIAL_FILE` (por defecto `/run/secrets/admin_password_inicial`). Si el archivo falta o está vacío, sale con código distinto de 0 sin tocar la base (R12). Crea `usuario` ACTIVO, rol `ADMIN`, hash Argon2id y `debe_cambiar = true`, sin TOTP: su primer ingreso es el mismo flujo de cualquier usuario. Si el correo ya existe, no cambia nada y sale con 0 (idempotente). Nunca escribe la contraseña en una salida ni en un log (R11).

## Contratos

| Contrato | Cambio (todo aditivo) |
|---|---|
| `contracts/openapi/bff-auth.yaml` → 0.2.0 | `SiguienteFactor` + `CAMBIO_PASSWORD`, `CONFIGURAR_TOTP`. Rutas nuevas: `POST /bff/auth/password/cambio`, `POST /bff/auth/totp/configuracion`, `POST /bff/auth/totp/configuracion/confirmacion`, `GET /bff/auth/condiciones`, `POST /bff/auth/condiciones/aceptacion`, `POST /bff/auth/consentimiento/revocacion`. Cabecera `Set-Cookie` en el 201 de `/face/enroll`; 403 de estado en `/totp` y `/face/challenge`. Lista blanca de `PENDIENTE_ENROLAMIENTO` en la descripción general y en `Sesion.estado`. |
| `contracts/openapi/auth-svc.yaml` → 0.2.0 | Enum de `siguiente_factor` en `/password`. Rutas nuevas: `POST /password/cambio`, `POST /totp/configuracion`, `POST /totp/configuracion/confirmacion`, `GET /condiciones/vigente`, `POST /consentimiento`, `POST /consentimiento/revocacion`. Descripciones de `/totp`, `/face/enroll/challenge` (supresión pendiente, 503), `/face/enroll` (fila a `ACTIVA`) y `/perfil` (`enrolamiento_requerido`). |
| `contracts/openapi/auth-bio.yaml` → 0.2.0 | Esquema `tokenSupresion` solo en `DELETE /plantillas/{usuario_ref}` (ADR-0019, TOK-018). |
| `contracts/token-interno/contrato.md` | «Regla del emisor» (TOK-017) y excepción del token de supresión de `auth-svc` (ADR-0019). |
| `contracts/shell-api.md` | Comportamiento con `PENDIENTE_ENROLAMIENTO` y significado del 403 en ese estado. |
| `contracts/README.md` | Filas de `bff-auth.yaml`, `auth-svc.yaml`, `auth-bio.yaml`, `token-interno` y `shell-api.md`. |

## Modelo de datos (diagrama 6)

| Almacén | Cambio (migraciones de expansión, R13) |
|---|---|
| `auth-db.sesion.estado` | `+ PENDIENTE_CAMBIO_PASSWORD`, `PENDIENTE_CONFIG_TOTP`, `PENDIENTE_ENROLAMIENTO`; `motivo_revocacion` admite `REVOCACION_CONSENTIMIENTO`. |
| `auth-db.estado_bloqueo` | `+ cuenta_bloqueada_hasta` TIMESTAMPTZ NULL. `fallos_password` ya existe. |
| `auth-db.factor_totp` | `activado_en` admite nulo (secreto provisional). |
| `auth-db.consentimiento_biometrico` | `+ suprimida_en` TIMESTAMPTZ NULL, con índice parcial `WHERE revocado_en IS NOT NULL AND suprimida_en IS NULL` para la tarea de reintento. |
| `auth-db.auditoria` | Eventos `REVOCACION_CONSENTIMIENTO` y `SUPRESION_PLANTILLA`. |
| `bio-db.jti_supresion` (nueva) | `jti` UUID PK, `expira_en` TIMESTAMPTZ. Se purgan las filas vencidas. |
| `auth-db.condiciones` (nueva, o configuración versionada) | `version`, `texto`, `vigente_desde`. La implementación puede leerla de un archivo versionado en la imagen; el contrato solo exige `GET /condiciones/vigente`. |
| Redis `presess:*` | `estado` admite los dos estados nuevos. |
| Redis `sess:*` | `+ estado` (`ACTIVA` o `PENDIENTE_ENROLAMIENTO`) y `expira_absoluta` de 15 min en `PENDIENTE_ENROLAMIENTO`. |
| Redis `user_sessions:{U}` | Incluye también las `sess:*` en `PENDIENTE_ENROLAMIENTO`; al regenerar el `sid`, el anterior sale y el nuevo entra en la misma transacción. |

## Diagramas afectados

- **3** (login): rama de `siguiente_factor` con `CAMBIO_PASSWORD` y `CONFIGURAR_TOTP`; bloqueo por contraseña.
- **6** (modelo de datos): tabla anterior.
- **7** (enrolamiento): paso 1 con primer ingreso en presesión; paso 2 «desde `PENDIENTE_ENROLAMIENTO` o `ACTIVA`»; paso 3 «No → no se continúa; solo cerrar sesión» (ADR-0016); fila de revocación con cierre de sesiones en el acto y supresión pendiente reintentada por `auth-svc`.
- **5** (DFD/STRIDE): flujo autenticado `auth-svc` → `bio-svc` con el token de supresión (ADR-0019).
- **8** (ciclo de sesión): estados `PENDIENTE_CAMBIO_PASSWORD`, `PENDIENTE_CONFIG_TOTP` y `PENDIENTE_ENROLAMIENTO` con sus rutas; transiciones a `PENDIENTE_ENROLAMIENTO` (confirmación del primer TOTP, TOTP sin rostro), a `ACTIVA` (enrolar) y a `ANÓNIMO` (15 min); umbral de `fallos_password` → bloqueo de 15 min, no `CUENTA_BLOQUEADA`.

La tarea 12 los actualiza.

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Una ruta nueva del `bff` queda abierta en `PENDIENTE_ENROLAMIENTO` | Lista blanca explícita con denegación por defecto ([SES-016]) y emisor que no firma para los servicios de dominio ([TOK-017]). |
| El shell interpreta el 403 como fin de sesión o monta un MFE | [FE-008] y `shell-api.md`. |
| Saltarse el cambio de contraseña o el TOTP con la presesión | Guarda por estado en el `bff` y en `auth-svc` ([AUT-019]). |
| 300 s no bastan para cambiar la contraseña y configurar TOTP | La rama `CONFIGURAR_TOTP` retoma el flujo con la contraseña nueva; no se amplía el TTL de la presesión, que no tiene CSRF. |
| El secreto TOTP se filtra por logs o caché | `Cache-Control: no-store`; nunca en logs (R11, [AUT-020]); cifrado con `totp_key` en reposo. Es el único secreto que llega al navegador, por la naturaleza de TOTP; no es una credencial de sesión (R1). |
| Bloqueo de 15 min provocado a propósito contra otro usuario | Exige intentos contra su cuenta; aceptado, como en [AUT-012]. El *password spraying* sigue siendo riesgo residual (descarte del límite por IP, cambio `huecos-spec-tabla-pr2`). |
| Robo de la clave de supresión o de `auth-svc` | Solo permite borrar plantillas (no leerlas, enrolar ni verificar), un `jti` por borrado, tokens de ≤ 60 s y clave separada de la aserción (ADR-0019, consecuencias). |
| Un reintento tardío borra una plantilla creada tras volver a dar el consentimiento | `creadas_antes = revocado_en` en todo borrado; `bio-svc` solo borra plantillas anteriores ([BIO-029]). |
| Supresión de la plantilla sin confirmar | La plantilla deja de usarse al revocar ([BIO-028]); reintento periódico idempotente sin intervención del usuario ([BIO-027]); ningún reto de enrolamiento con supresión pendiente ([BIO-026]). |
| El usuario cree que su plantilla ya no existe cuando la supresión sigue pendiente | La plantilla ya no se usa para nada; la supresión se completa sola y queda auditada (`SUPRESION_PLANTILLA`). El 204 confirma la revocación, no la supresión física. |
| Intentos de enrolamiento sin límite en `PENDIENTE_ENROLAMIENTO` (coste de la comparación 1:N) | TTL de 15 min; límite de 3 intentos con #83. |
| Contraseña del primer administrador expuesta | Solo como Docker secret, nunca en salida ni logs, y temporal: se cambia en el primer ingreso ([AUT-024]). |
| Coerción del consentimiento (LOPDP) | Justificado como caso de estudio con participantes voluntarios (ADR-0016, Limitaciones). |
