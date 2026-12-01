# sesion — Especificación

## Propósito
Sesión basada en una cookie opaca detrás del BFF, protegida contra CSRF y fijación, con expiración y revocación en el servidor y cierre coordinado entre pestañas. Fuente: diagramas 4 y 8; decisiones D1–D4. Corrige los hallazgos #1 y #12 de LoginSWS.

## Requisitos

### Requisito: Cookie de sesión opaca y endurecida
El sistema DEBE usar solo `__Host-sid` (o `__Host-presid`) con `HttpOnly; Secure; SameSite=Strict; Path=/` y sin `Domain`. Ningún token llega al navegador.

#### Scenario: [SES-001] Atributos de la cookie de sesión
- **Nivel**: aceptacion
- **WHEN** se completa el segundo factor
- **THEN** `Set-Cookie: __Host-sid` tiene `HttpOnly`, `Secure`, `SameSite=Strict`, `Path=/` y no tiene `Domain`

#### Scenario: [SES-002] Ningún token en almacenamiento del navegador
- **Nivel**: aceptacion
- **GIVEN** una sesión activa navegando por los cuatro MFE
- **THEN** `localStorage`, `sessionStorage`, IndexedDB y `document.cookie` no contienen ningún JWT ni el identificador de sesión

#### Scenario: [SES-003] El identificador se regenera al activar
- **Nivel**: servicio
- **WHEN** una sesión pasa de pendiente a ACTIVA
- **THEN** el identificador nuevo es distinto del de la presesión y la presesión deja de existir en Redis

### Requisito: Protección CSRF
El sistema DEBE exigir `X-CSRF-Token` igual al secreto de la sesión, `Origin` propio y `Content-Type: application/json` en operaciones de `/graphql/*` y `/bff/*` que cambian estado.

#### Scenario: [SES-004] Falta de token CSRF devuelve 403
- **Nivel**: aceptacion
- **WHEN** una petición `POST /graphql/<módulo>` con cookie válida no incluye `X-CSRF-Token`
- **THEN** responde 403 y no llama a ningún servicio

#### Scenario: [SES-005] Origin ajeno devuelve 403
- **Nivel**: servicio
- **WHEN** llega una petición con `Origin` distinto del propio
- **THEN** responde 403 y se registra en auditoría

### Requisito: Expiración y revocación en el servidor
El sistema DEBE expirar la sesión tras 15 min sin actividad o 8 h absolutas, y DEBE poder revocarla desde el servidor.

#### Scenario: [SES-006] Expiración por inactividad
- **Nivel**: servicio
- **GIVEN** una sesión sin peticiones durante 15 min
- **WHEN** llega una nueva petición
- **THEN** recibe 401

#### Scenario: [SES-007] Expiración absoluta aunque haya actividad
- **Nivel**: servicio
- **GIVEN** una sesión con actividad continua
- **WHEN** se cumplen 8 h desde su creación
- **THEN** la siguiente petición recibe 401

#### Scenario: [SES-008] Revocación por administrador
- **Nivel**: aceptacion
- **WHEN** un ADMIN revoca las sesiones de un usuario
- **THEN** la siguiente petición de ese usuario recibe 401 y `sesion.motivo_revocacion` queda registrado

### Requisito: Cierre coordinado entre pestañas y MFE
El sistema DEBE propagar el fin de sesión a todas las pestañas y microfrontends mediante `BroadcastChannel('auth')`.

#### Scenario: [SES-009] Logout cierra todas las pestañas
- **Nivel**: aceptacion
- **GIVEN** dos pestañas abiertas con sesión activa
- **WHEN** el usuario cierra sesión en una
- **THEN** la otra limpia su estado y redirige a `/sso` sin recargar manualmente

#### Scenario: [SES-010] Un 401 en cualquier MFE termina la sesión en la UI
- **Nivel**: aceptacion
- **WHEN** cualquier MFE recibe 401 del `bff`
- **THEN** el shell publica `session:ended` y todos los MFE limpian su caché
