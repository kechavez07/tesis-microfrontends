# autenticacion — Especificación

## Propósito
Autenticación de dos factores decidida en el servidor: contraseña (Argon2id) y luego rostro o TOTP. Fuente: diagrama 3, diagrama 8, decisiones D1, D9, D11. Corrige los hallazgos #1, #7, #9 y #13 de LoginSWS.

## Requisitos

### Requisito: El primer factor no otorga acceso a datos
El sistema DEBE crear solo una sesión pendiente tras una contraseña válida y NO DEBE emitir ninguna credencial con acceso a datos de negocio hasta completar el segundo factor.

#### Scenario: [AUT-001] Contraseña válida crea sesión pendiente
- **Nivel**: aceptacion
- **GIVEN** un usuario ACTIVO con biometría enrolada
- **WHEN** envía `POST /bff/auth/password` con credenciales correctas
- **THEN** recibe `Set-Cookie: __Host-presid` con `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=300`
- **AND** la respuesta indica `siguiente_factor: FACE`
- **AND** no recibe `__Host-sid` ni ningún token en el cuerpo

#### Scenario: [AUT-002] La sesión pendiente no accede a datos
- **Nivel**: aceptacion
- **GIVEN** un navegador con solo `__Host-presid`
- **WHEN** llama a `POST /graphql/<módulo>` o `GET /bff/session`
- **THEN** recibe 401

#### Scenario: [AUT-003] Sin biometría el siguiente factor es TOTP
- **Nivel**: servicio
- **GIVEN** un usuario sin plantilla activa o con `biometria_deshabilitada = true`
- **WHEN** su contraseña es válida
- **THEN** `auth-svc` responde `siguiente_factor: TOTP`

### Requisito: Respuestas uniformes sin enumeración
El sistema DEBE responder igual, en contenido y en tiempo comparable, ante cuenta inexistente, cuenta bloqueada o contraseña incorrecta.

#### Scenario: [AUT-004] Mismo mensaje para cuenta inexistente y contraseña incorrecta
- **Nivel**: aceptacion
- **WHEN** se intenta iniciar sesión con un correo inexistente y, por separado, con un correo válido y contraseña incorrecta
- **THEN** ambas respuestas tienen el mismo código HTTP y el mismo cuerpo

#### Scenario: [AUT-005] Verificación en tiempo comparable
- **Nivel**: servicio
- **WHEN** `auth-svc` verifica un correo inexistente
- **THEN** ejecuta una verificación Argon2id contra un hash ficticio antes de responder

#### Scenario: [AUT-006] Cada intento queda registrado
- **Nivel**: servicio
- **WHEN** ocurre cualquier intento de contraseña, rostro o TOTP
- **THEN** se inserta `intento_autenticacion` con factor, resultado, IP y `correlation_id`, sin la contraseña ni el código
- **AND** una petición a `POST /password` de `auth-svc` rechazada antes de evaluar la credencial no es un intento y no inserta `intento_autenticacion`: con token interno inválido (401), con un cuerpo que no cumple el esquema (400 `{error: "solicitud_invalida"}`) o con el verificador Argon2id saturado (503 `{error: "servicio_no_disponible"}`)
- **AND** con el verificador saturado, la respuesta es la misma exista o no la cuenta, y esté activa, inactiva o bloqueada, no se crea la fila `sesion` y queda un log `password_saturated` con `correlation_id`

### Requisito: Factor alternativo TOTP
El sistema DEBE aceptar TOTP RFC 6238 con ventana ±1 paso y rechazar la reutilización de un paso ya usado.

#### Scenario: [AUT-007] TOTP válido activa la sesión
- **Nivel**: aceptacion
- **GIVEN** una sesión pendiente `PENDIENTE_TOTP`
- **WHEN** envía `POST /bff/auth/totp` con un código válido
- **THEN** recibe `__Host-sid` y la sesión tiene `amr = ["pwd","otp"]`

#### Scenario: [AUT-008] TOTP reutilizado se rechaza
- **Nivel**: servicio
- **GIVEN** un código ya aceptado en el paso N
- **WHEN** se envía otra vez dentro de la ventana
- **THEN** se rechaza y se registra `FALLO_CREDENCIAL`

### Requisito: Cambio de contraseña seguro
El sistema DEBE exigir la contraseña actual al cambiarla. El cambio solo existe en el primer ingreso; cambiarla con sesión `ACTIVA`, y revocar entonces las demás sesiones, queda como trabajo futuro.

#### Scenario: [AUT-009] Cambio sin contraseña actual se rechaza
- **Nivel**: servicio
- **WHEN** se solicita cambiar la contraseña sin la actual o con una incorrecta
- **THEN** se rechaza sin modificar el hash

#### Scenario: [AUT-010] Cambio de contraseña revoca sesiones (retirado)
- **Nivel**: servicio
- Retirado (#357): no hay cambio de contraseña con sesión `ACTIVA`. Este bloque se elimina cuando `qa-aceptacion` borre su `test.fixme`; el ID no se reutiliza.

### Requisito: Límite de intentos de TOTP por presesión y por cuenta
El sistema DEBE eliminar la presesión tras 5 códigos TOTP fallidos en ella, y DEBE bloquear la cuenta 15 min tras 5 fallos de TOTP acumulados en la cuenta, aunque se repartan entre presesiones distintas. Durante el bloqueo, el paso de contraseña DEBE responder la misma respuesta uniforme de [AUT-004] y el paso TOTP DEBE rechazar incluso un código válido.

#### Scenario: [AUT-011] Cinco TOTP fallidos en una presesión la eliminan
- **Nivel**: servicio
- **GIVEN** una presesión (`PENDIENTE_TOTP` o `PENDIENTE_ROSTRO`) con 4 códigos TOTP fallidos
- **WHEN** envía `POST /bff/auth/totp` con un quinto código incorrecto
- **THEN** responde 401 genérico con `Set-Cookie: __Host-presid=; Max-Age=0`
- **AND** `presess:{presid_hash}` ya no existe en `session-store`
- **AND** un `POST /bff/auth/totp` posterior con esa cookie y un código válido recibe 401 y no crea `__Host-sid`

#### Scenario: [AUT-012] Cinco TOTP fallidos acumulados en la cuenta la bloquean 15 minutos
- **Nivel**: servicio
- **GIVEN** un usuario con 4 fallos de TOTP acumulados en `estado_bloqueo.fallos_totp`, repartidos entre presesiones distintas y sin un TOTP correcto entre ellos
- **WHEN** falla un quinto código TOTP desde una presesión nueva
- **THEN** la cuenta queda bloqueada hasta `now() + 15 min` y se registra `intento_autenticacion` con `factor = TOTP` y `resultado = BLOQUEADO`
- **AND** durante el bloqueo, `POST /bff/auth/password` con la contraseña correcta responde lo mismo que en [AUT-004] y no crea `__Host-presid`
- **AND** durante el bloqueo, un TOTP válido enviado desde una presesión que ya existía se rechaza con 401 genérico
- **AND** un TOTP correcto fuera del bloqueo pone `fallos_totp = 0`

### Requisito: Bloqueo de la cuenta por contraseñas fallidas
El sistema DEBE bloquear la cuenta 15 min tras 5 contraseñas fallidas acumuladas en ella. Durante el bloqueo, el paso de contraseña DEBE responder exactamente lo mismo que ante una contraseña incorrecta o una cuenta inexistente ([AUT-004]), DEBE seguir ejecutando la verificación Argon2id ([AUT-005]) y NO DEBE crear presesión.

#### Scenario: [AUT-013] Cinco contraseñas fallidas bloquean la cuenta 15 minutos
- **Nivel**: servicio
- **GIVEN** un usuario con `estado_bloqueo.fallos_password = 4` y sin bloqueo vigente
- **WHEN** envía `POST /bff/auth/password` con una contraseña incorrecta
- **THEN** `estado_bloqueo.cuenta_bloqueada_hasta = now() + 15 min` y se registra `intento_autenticacion` con `factor = PASSWORD` y `resultado = BLOQUEADO`
- **AND** durante el bloqueo, `POST /bff/auth/password` con la contraseña correcta responde el mismo código y el mismo cuerpo que [AUT-004], no envía `Set-Cookie: __Host-presid` y ejecuta igualmente la verificación Argon2id
- **AND** pasado el bloqueo, la contraseña correcta responde 200 con `__Host-presid` y pone `fallos_password = 0`

#### Scenario: [AUT-014] El bloqueo no revela si la cuenta existe
- **Nivel**: aceptacion
- **GIVEN** una cuenta existente E y un correo X que no corresponde a ninguna cuenta
- **WHEN** se envían 6 `POST /bff/auth/password` con contraseña incorrecta para E y 6 para X, y después uno con la contraseña correcta de E
- **THEN** las 13 respuestas tienen el mismo código HTTP y el mismo cuerpo
- **AND** ninguna de ellas envía `Set-Cookie`

### Requisito: Primer ingreso con contraseña temporal y TOTP en presesión
Un usuario con contraseña temporal (`credencial_password.debe_cambiar = true`) DEBE cambiarla y después configurar TOTP, ambas cosas con `__Host-presid` y en ese orden. La contraseña nueva DEBE tener entre 12 y 256 caracteres y ser distinta de la actual. Ninguna presesión de primer ingreso DEBE poder saltarse un paso. Al confirmar el primer código TOTP, la sesión DEBE pasar a `__Host-sid` en `PENDIENTE_ENROLAMIENTO` con `amr = ["pwd","otp"]` (ADR-0016, opción A del issue #82).

#### Scenario: [AUT-015] Una contraseña temporal pide cambiarla
- **Nivel**: aceptacion
- **GIVEN** un usuario ACTIVO con `debe_cambiar = true`
- **WHEN** envía `POST /bff/auth/password` con su contraseña temporal
- **THEN** recibe 200 con `{siguiente_factor: "CAMBIO_PASSWORD"}` y `Set-Cookie: __Host-presid` con `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=300`
- **AND** no recibe `__Host-sid`, y con esa presesión `GET /bff/session` y `POST /graphql/<módulo>` responden 401

#### Scenario: [AUT-016] Cambiar la contraseña temporal lleva a configurar TOTP
- **Nivel**: servicio
- **GIVEN** una presesión en `PENDIENTE_CAMBIO_PASSWORD` de un usuario sin TOTP activado
- **WHEN** envía `POST /bff/auth/password/cambio` con `password_actual` igual a la temporal y una `password_nueva` válida
- **THEN** recibe 200 con `{siguiente_factor: "CONFIGURAR_TOTP"}` y sin `Set-Cookie: __Host-sid`
- **AND** `credencial_password.hash` verifica la contraseña nueva y no la temporal, `debe_cambiar = false` y `cambiado_en` no nulo
- **AND** la presesión pasa a `PENDIENTE_CONFIG_TOTP` y la fila `sesion` de `auth-db` también
- **AND** si el usuario ya tenía un TOTP activado, el mismo cambio responde `{siguiente_factor: "TOTP"}`, la presesión pasa a `PENDIENTE_TOTP` y `POST /totp/configuracion` de `auth-svc` con esa fila responde 403 sin cambiar `factor_totp`

#### Scenario: [AUT-017] Una contraseña nueva fuera de la política se rechaza
- **Nivel**: servicio
- **GIVEN** una presesión en `PENDIENTE_CAMBIO_PASSWORD`
- **WHEN** envía `POST /bff/auth/password/cambio` con la `password_actual` correcta y una `password_nueva` igual a la actual, de 11 caracteres o de 257 caracteres
- **THEN** responde 400 `{error: "solicitud_invalida"}` en los tres casos
- **AND** `credencial_password.hash` no cambia, `debe_cambiar` sigue en `true` y la presesión sigue en `PENDIENTE_CAMBIO_PASSWORD`

#### Scenario: [AUT-018] Una contraseña actual incorrecta en el cambio cuenta como fallo
- **Nivel**: servicio
- **GIVEN** una presesión en `PENDIENTE_CAMBIO_PASSWORD` de un usuario con `fallos_password = 4`
- **WHEN** envía `POST /bff/auth/password/cambio` con una `password_actual` incorrecta
- **THEN** responde 401 genérico con `Set-Cookie: __Host-presid=; Max-Age=0` y `presess:{presid_hash}` ya no existe
- **AND** la cuenta queda bloqueada como en [AUT-013] y el hash no cambia
- **AND** con `fallos_password` menor que 4, el mismo error responde 401 genérico, incrementa `fallos_password` y la presesión sigue viva
- **AND** si la cuenta queda bloqueada desde otra presesión mientras esta sigue abierta, una `password_actual` **correcta** responde también 401 genérico con `__Host-presid=; Max-Age=0`, y ni el hash ni `debe_cambiar` cambian

#### Scenario: [AUT-019] Una presesión de primer ingreso no se salta pasos
- **Nivel**: servicio
- **GIVEN** una presesión en `PENDIENTE_CAMBIO_PASSWORD` y otra en `PENDIENTE_CONFIG_TOTP`
- **WHEN** la primera llama a `POST /bff/auth/totp/configuracion`, `POST /bff/auth/totp`, `POST /bff/auth/face/challenge` o `POST /bff/auth/totp/configuracion/confirmacion`, y la segunda a `POST /bff/auth/password/cambio`, `POST /bff/auth/totp` o `POST /bff/auth/face/challenge`
- **THEN** cada llamada responde 403 `{error: "prohibido"}` sin llamar a `auth-svc`
- **AND** una presesión en `PENDIENTE_TOTP` o `PENDIENTE_ROSTRO` que llama a `POST /bff/auth/password/cambio` o a `POST /bff/auth/totp/configuracion` también recibe 403

#### Scenario: [AUT-020] Configurar TOTP entrega un secreto provisional
- **Nivel**: servicio
- **GIVEN** una presesión en `PENDIENTE_CONFIG_TOTP`
- **WHEN** envía `POST /bff/auth/totp/configuracion`
- **THEN** recibe 200 con `{otpauth_uri}` de tipo `otpauth://totp/` con un secreto de al menos 160 bits y `Cache-Control: no-store`
- **AND** `factor_totp` guarda solo `secreto_cifrado` con `activado_en` nulo, y ningún log del `bff` ni de `auth-svc` contiene el secreto ni la URI
- **AND** una segunda llamada en la misma presesión sustituye el secreto provisional, y un código del primero ya no confirma

#### Scenario: [AUT-021] Confirmar el primer TOTP da una sesión pendiente de enrolamiento
- **Nivel**: aceptacion
- **GIVEN** una presesión en `PENDIENTE_CONFIG_TOTP` con un secreto provisional emitido
- **WHEN** envía `POST /bff/auth/totp/configuracion/confirmacion` con un código válido de ese secreto
- **THEN** recibe 204 con `Set-Cookie: __Host-sid` (`HttpOnly; Secure; SameSite=Strict; Path=/`, sin `Domain`) y `__Host-presid=; Max-Age=0`, y ningún token en el cuerpo
- **AND** `GET /bff/session` con la cookie nueva responde 200 con `estado: "PENDIENTE_ENROLAMIENTO"` y su `sid_hash` está en `user_sessions:{U}`
- **AND** la petición con la `__Host-presid` anterior recibe 401

#### Scenario: [AUT-022] Un código de confirmación incorrecto no activa TOTP
- **Nivel**: servicio
- **GIVEN** una presesión en `PENDIENTE_CONFIG_TOTP` con un secreto provisional emitido
- **WHEN** envía `POST /bff/auth/totp/configuracion/confirmacion` con un código incorrecto
- **THEN** responde 401 genérico sin `__Host-sid`, `factor_totp.activado_en` sigue nulo y se registra `intento_autenticacion` con `factor = TOTP` y `resultado = FALLO_CREDENCIAL`
- **AND** el fallo cuenta para el límite por presesión de [AUT-011] y el de la cuenta de [AUT-012]
- **AND** si la cuenta queda bloqueada desde otra presesión (`cuenta_bloqueada_hasta > now()`) mientras esta sigue abierta, un código **válido** en `POST /bff/auth/totp/configuracion/confirmacion`, o una llamada a `POST /bff/auth/totp/configuracion`, responde 401 genérico con `Set-Cookie: __Host-presid=; Max-Age=0`, `presess:{presid_hash}` ya no existe, `activado_en` sigue nulo y no se emite `__Host-sid`

#### Scenario: [AUT-023] Sin rostro registrado, el TOTP lleva a PENDIENTE_ENROLAMIENTO
- **Nivel**: servicio
- **GIVEN** un usuario con TOTP activado y sin plantilla activa o sin consentimiento biométrico vigente (primer ingreso interrumpido o consentimiento revocado), con una presesión en `PENDIENTE_TOTP`
- **WHEN** envía `POST /bff/auth/totp` con un código válido
- **THEN** recibe 204 con `__Host-sid` y `GET /bff/session` responde `estado: "PENDIENTE_ENROLAMIENTO"`
- **AND** la fila `sesion` de `auth-db` tiene `estado = PENDIENTE_ENROLAMIENTO` y `amr = {pwd,otp}`, y `GET /perfil` de `auth-svc` responde `enrolamiento_requerido: true`

### Requisito: Primer administrador desde un Docker secret
`auth-svc` DEBE ofrecer un comando que cree el primer administrador con la contraseña leída de un Docker secret (R12). El administrador DEBE quedar con contraseña temporal, de modo que su primer ingreso siga el mismo flujo que el de cualquier usuario. El comando DEBE ser idempotente y NO DEBE escribir la contraseña en ninguna salida.

#### Scenario: [AUT-024] El comando crea el primer administrador desde el secreto
- **Nivel**: servicio
- **GIVEN** `auth-db` sin ningún usuario con el correo C y el archivo de `ADMIN_PASSWORD_INICIAL_FILE` (por defecto `/run/secrets/admin_password_inicial`) con una contraseña P
- **WHEN** se ejecuta `python -m auth_svc.crear_admin --email C`
- **THEN** sale con código 0 y existe un `usuario` con correo C, estado ACTIVO, rol `ADMIN`, `debe_cambiar = true`, sin `factor_totp` activado y con un hash Argon2id que verifica P
- **AND** ni la salida estándar, ni la de errores, ni los logs contienen P
- **AND** ejecutarlo otra vez sale con código 0 sin crear otro usuario ni cambiar el hash

#### Scenario: [AUT-025] Sin el secreto el comando falla sin crear nada
- **Nivel**: servicio
- **GIVEN** que el archivo de `ADMIN_PASSWORD_INICIAL_FILE` no existe o está vacío
- **WHEN** se ejecuta `python -m auth_svc.crear_admin --email C`
- **THEN** sale con un código distinto de 0 y un mensaje que nombra el secreto que falta
- **AND** `auth-db` no tiene ningún `usuario` nuevo
