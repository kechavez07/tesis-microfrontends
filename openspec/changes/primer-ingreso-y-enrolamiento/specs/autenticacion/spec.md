# autenticacion — Delta del cambio `primer-ingreso-y-enrolamiento`

Fuente: issue #82, `docs/arquitectura/alcance-funcional.md` (sección 1, «Primer ingreso» y «Bloqueos»; «Datos de semillas»), ADR-0016, decisiones D1, D9, D11, R12 y R14, diagramas 3, 6 y 8. Contratos: `contracts/openapi/bff-auth.yaml` y `contracts/openapi/auth-svc.yaml` (versión 0.2.0).

Complementa [AUT-004] (respuesta uniforme), [AUT-009] (el cambio de contraseña exige la actual) y [AUT-011]/[AUT-012] (límite de TOTP). [AUT-003] y [AUT-007] siguen siendo ciertos sin cambios: lo nuevo es lo que pasa después del TOTP cuando el usuario no tiene rostro registrado ([AUT-023]).

## ADDED Requirements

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
