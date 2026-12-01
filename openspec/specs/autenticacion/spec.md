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
El sistema DEBE exigir la contraseña actual y revocar todas las sesiones del usuario al cambiarla.

#### Scenario: [AUT-009] Cambio sin contraseña actual se rechaza
- **Nivel**: servicio
- **WHEN** se solicita cambiar la contraseña sin la actual o con una incorrecta
- **THEN** se rechaza sin modificar el hash

#### Scenario: [AUT-010] Cambio de contraseña revoca sesiones
- **Nivel**: aceptacion
- **GIVEN** un usuario con sesiones activas en dos navegadores
- **WHEN** cambia su contraseña desde uno
- **THEN** la siguiente petición del otro navegador recibe 401
