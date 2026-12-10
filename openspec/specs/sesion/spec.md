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
El sistema DEBE propagar el fin de sesión a todas las pestañas y microfrontends mediante `BroadcastChannel('auth')`. En los documentos del shell lo publica el shell; en `/admin`, que no carga el shell, lo publica el adaptador del contrato de `mf-admin`.

#### Scenario: [SES-009] Logout cierra todas las pestañas
- **Nivel**: aceptacion
- **GIVEN** dos pestañas abiertas con sesión activa
- **WHEN** el usuario cierra sesión en una
- **THEN** la otra limpia su estado y redirige a `/sso` sin recargar manualmente

#### Scenario: [SES-010] Un 401 en cualquier MFE termina la sesión en la UI
- **Nivel**: aceptacion
- **WHEN** cualquier MFE recibe 401 del `bff`, sea un módulo montado en el shell (`mf-academico`, `mf-biblioteca`) o una aplicación por ruta (`mf-admin`)
- **THEN** se publica `session:ended` en `BroadcastChannel('auth')`: lo publica el shell para los módulos montados y el adaptador de `mf-admin` en `/admin`
- **AND** todos los MFE abiertos en cualquier pestaña limpian su caché y la pestaña que recibió el 401 termina en `/sso`

### Requisito: Logout revocado en el servidor y registrado por su dueño
Al cerrar sesión, el `bff` DEBE eliminar la sesión de `session-store` y expirar la cookie, y DEBE pedir a `auth-svc` que registre `revocada_en` y `motivo_revocacion = LOGOUT` en `auth-db`. El `bff` NO DEBE escribir en `auth-db` (R10). La revocación en Redis NO DEBE depender de que `auth-svc` responda.

#### Scenario: [SES-011] Logout invalida la cookie de inmediato
- **Nivel**: aceptacion
- **GIVEN** una sesión ACTIVA con `__Host-sid` y `X-CSRF-Token` válidos
- **WHEN** envía `POST /bff/auth/logout`
- **THEN** recibe 204 con `Set-Cookie: __Host-sid=; Max-Age=0` y los atributos `HttpOnly; Secure; SameSite=Strict; Path=/`
- **AND** una petición posterior a `GET /bff/session` o `POST /graphql/<módulo>` con la cookie anterior recibe 401

#### Scenario: [SES-012] El bff borra la sesión y auth-svc registra la revocación
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA `sess:{sid_hash}` con `sesion_ref` del usuario U
- **WHEN** el `bff` atiende `POST /bff/auth/logout`
- **THEN** `sess:{sid_hash}` ya no existe y `sid_hash` ya no pertenece a `user_sessions:{U}`
- **AND** el `bff` llama a `POST /sesiones/{sesion_ref}/revocacion` de `auth-svc` con `{motivo: "LOGOUT"}` y un token interno `aud=auth-svc`, `sub=U`
- **AND** en `auth-db` la fila `sesion` con `id = sesion_ref` tiene `estado = REVOCADA`, `revocada_en` no nulo y `motivo_revocacion = LOGOUT`
- **AND** el `bff` no abre ninguna conexión a `auth-db`

#### Scenario: [SES-013] El logout no depende de auth-svc
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA y `auth-svc` que no responde o responde 5xx
- **WHEN** el `bff` atiende `POST /bff/auth/logout`
- **THEN** responde 204 y expira la cookie, y `sess:{sid_hash}` ya no existe
- **AND** registra un error con `correlation_id` y `sesion_ref`, sin la cookie, el `sid` ni el token interno (R11)

#### Scenario: [SES-014] Logout sin CSRF válido no cierra la sesión
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA
- **WHEN** llega `POST /bff/auth/logout` sin `X-CSRF-Token`, con uno distinto del secreto de la sesión o con `Origin` ajeno
- **THEN** responde 403, la sesión sigue en `session-store` y no se llama a `auth-svc`

### Requisito: Acceso restringido en PENDIENTE_ENROLAMIENTO
En `PENDIENTE_ENROLAMIENTO`, el `bff` DEBE permitir solo `GET /bff/session`, `POST /bff/auth/logout`, `GET /bff/auth/condiciones`, `POST /bff/auth/condiciones/aceptacion`, `POST /bff/auth/face/enroll/challenge` y `POST /bff/auth/face/enroll`, y DEBE responder 403 a cualquier otra ruta, incluida cualquiera que no esté registrada en la lista (fallo cerrado). Responde 403, no 401, para que el shell no lo trate como fin de sesión. El estado DEBE durar como máximo 15 min desde su creación, aunque haya actividad.

#### Scenario: [SES-015] GraphQL responde 403 en PENDIENTE_ENROLAMIENTO
- **Nivel**: aceptacion
- **GIVEN** una sesión en `PENDIENTE_ENROLAMIENTO` con `__Host-sid` y `X-CSRF-Token` válidos
- **WHEN** envía `POST /graphql/admin`, `POST /graphql/academico` y `POST /graphql/biblioteca` con una operación válida
- **THEN** las tres responden 403 con `{error: "prohibido"}`, no 401
- **AND** después, `GET /bff/session` con la misma cookie responde 200 con `estado: "PENDIENTE_ENROLAMIENTO"`

#### Scenario: [SES-016] La lista blanca de PENDIENTE_ENROLAMIENTO falla cerrada
- **Nivel**: servicio
- **GIVEN** una sesión en `PENDIENTE_ENROLAMIENTO` con CSRF válido y una ruta `GET /bff/prueba-no-listada` registrada solo en la prueba, fuera de la lista blanca
- **WHEN** llama a esa ruta, a `POST /graphql/<módulo>`, a `POST /bff/auth/consentimiento/revocacion`, a `POST /bff/auth/totp` o a `POST /bff/auth/face/challenge`
- **THEN** todas responden 403 `{error: "prohibido"}`, el manejador de la ruta no se ejecuta, no se llama a ningún servicio y no se emite ningún token interno
- **AND** las seis rutas de la lista blanca sí llegan a su manejador

#### Scenario: [SES-017] PENDIENTE_ENROLAMIENTO caduca a los 15 minutos aunque haya actividad
- **Nivel**: servicio
- **GIVEN** una sesión creada en `PENDIENTE_ENROLAMIENTO` que hace `GET /bff/session` cada minuto
- **WHEN** se cumplen 15 min desde su creación sin haber registrado el rostro
- **THEN** la siguiente petición responde 401 y `sess:{sid_hash}` ya no existe en `session-store`
- **AND** el TTL de `sess:{sid_hash}` nunca supera los segundos que faltan para esos 15 min

### Requisito: Registrar el rostro activa la sesión
Solo un enrolamiento correcto DEBE pasar la sesión de `PENDIENTE_ENROLAMIENTO` a `ACTIVA`. Al hacerlo, el `bff` DEBE regenerar el identificador de sesión y el secreto CSRF ([SES-003]), y `auth-svc` DEBE pasar la fila `sesion` a `ACTIVA`. Un enrolamiento fallido NO DEBE cambiar el estado.

#### Scenario: [SES-018] Registrar el rostro pasa la sesión a ACTIVA
- **Nivel**: servicio
- **GIVEN** una sesión en `PENDIENTE_ENROLAMIENTO` con consentimiento vigente y un reto de enrolamiento vigente
- **WHEN** `POST /bff/auth/face/enroll` termina con 201 `{resultado: "ENROLADO"}`
- **THEN** la respuesta lleva `Set-Cookie: __Host-sid` con un identificador distinto del anterior, y la cookie anterior recibe 401
- **AND** `GET /bff/session` con la cookie nueva responde `estado: "ACTIVA"` y un `csrfToken` distinto del anterior
- **AND** `user_sessions:{U}` contiene el `sid_hash` nuevo y no el anterior
- **AND** la fila `sesion` de `auth-db` tiene `estado = ACTIVA`, y a partir de ahí rigen la inactividad de 15 min y la expiración absoluta de 8 h ([SES-006], [SES-007])

#### Scenario: [SES-019] Un enrolamiento fallido no activa la sesión
- **Nivel**: servicio
- **GIVEN** una sesión en `PENDIENTE_ENROLAMIENTO`
- **WHEN** `POST /bff/auth/face/enroll` responde 409 (reto inválido) o 422 (enrolamiento no superado)
- **THEN** la respuesta no lleva `Set-Cookie`, `GET /bff/session` sigue respondiendo `estado: "PENDIENTE_ENROLAMIENTO"` y `POST /graphql/<módulo>` sigue respondiendo 403
