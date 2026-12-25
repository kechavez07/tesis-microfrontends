# composicion-frontend — Especificación

## Propósito
Composición de cuatro microfrontends heterogéneos (React, Next.js, Angular) bajo un shell en el mismo origen, con carga por rol y un único contrato de llamada. Fuente: diagrama 2, decisiones D2–D4, `contracts/shell-api.md`.

## Requisitos

### Requisito: Mismo origen por rutas
El sistema DEBE servir shell, MFE, `/bff/*` y `/graphql/*` desde un único origen.

#### Scenario: [FE-001] Todas las rutas comparten origen
- **Nivel**: aceptacion
- **WHEN** se navega a `/`, `/sso`, `/admin`, `/academico` y `/biblioteca`
- **THEN** todas las peticiones de datos van al mismo origen y no hay respuestas con `Access-Control-Allow-Credentials`

### Requisito: Carga de remotos por rol
El shell DEBE cargar solo los módulos que permiten los roles de la sesión, según su registro de módulos (`contracts/manifiesto.md`). Para un módulo no permitido NO DEBE pedir su `manifest.json` ni su script.

#### Scenario: [FE-002] Un rol sin permiso no descarga el módulo
- **Nivel**: aceptacion
- **GIVEN** una sesión `ACTIVA` cuyo único rol es ADMIN
- **WHEN** navega a `/academico` y después a `/biblioteca`
- **THEN** el shell muestra "Sin acceso" en ambas rutas
- **AND** durante el recorrido no hay ninguna petición a `/mf/academico/*` ni a `/mf/biblioteca/*`, y no existe ningún elemento `mf-academico` ni `mf-biblioteca` en el documento

#### Scenario: [FE-003] Cada rol ve su menú
- **Nivel**: aceptacion
- **WHEN** inician sesión un ESTUDIANTE, un DOCENTE y un ADMIN
- **THEN** cada uno ve solo las secciones de su rol

### Requisito: Contrato de llamada único
Cada MFE DEBE hacer sus llamadas mediante el contrato del shell, con `credentials: 'include'` y `X-CSRF-Token`.

#### Scenario: [FE-004] Los cuatro MFE envían cabecera CSRF y cookie
- **Nivel**: aceptacion
- **WHEN** cada MFE ejecuta una operación de datos
- **THEN** la petición lleva `X-CSRF-Token` y la cookie, y ninguna lleva `Authorization`

#### Scenario: [FE-005] Ningún MFE llama a un backend directamente
- **Nivel**: aceptacion
- **WHEN** se registran todas las peticiones de red durante un recorrido completo
- **THEN** solo hay peticiones a activos estáticos, `/bff/*` y `/graphql/*`

### Requisito: Cámara solo en el MFE de SSO
El sistema DEBE limitar el uso de la cámara al propio origen y al flujo de `mf-sso`.

#### Scenario: [FE-006] Política de permisos de cámara
- **Nivel**: aceptacion
- **THEN** las respuestas HTML incluyen `Permissions-Policy: camera=(self)`

#### Scenario: [FE-007] MediaPipe se sirve localmente con integridad
- **Nivel**: aceptacion
- **WHEN** `mf-sso` carga MediaPipe
- **THEN** el WASM y los modelos se sirven desde el mismo origen con versión fijada y sin peticiones a CDN

### Requisito: El shell no monta módulos con la sesión pendiente de enrolamiento
Si `GET /bff/session` responde `estado = PENDIENTE_ENROLAMIENTO`, el shell NO DEBE montar ningún MFE de dominio ni llamar a `/graphql/*`, y DEBE llevar al usuario a `/sso` para completar las condiciones y el registro del rostro. Un 403 de `/graphql/*` NO DEBE tratarse como fin de sesión.

#### Scenario: [FE-008] El shell lleva a /sso una sesión pendiente de enrolamiento
- **Nivel**: aceptacion
- **GIVEN** un navegador con una sesión en `PENDIENTE_ENROLAMIENTO`
- **WHEN** abre `/`, `/academico` o `/biblioteca`
- **THEN** termina en `/sso` mostrando el paso de condiciones o de registro del rostro
- **AND** durante el recorrido no se pide ningún `manifest.json` ni script de `/mf/academico/` o `/mf/biblioteca/` ni ningún documento de `/admin` (ADR-0015), y no hay ninguna petición a `/graphql/*`
- **AND** no se publica `session:ended` en `BroadcastChannel('auth')` y la cookie sigue siendo válida (`GET /bff/session` responde 200)

### Requisito: Carga por manifiesto con integridad
El shell DEBE cargar cada módulo montado desde `/mf/<nombre>/manifest.json` con `<script type="module" integrity>` y DEBE fallar cerrado si el manifiesto o el script no son válidos.

#### Scenario: [FE-009] El shell carga el módulo desde su manifiesto con integrity
- **Nivel**: aceptacion
- **GIVEN** una sesión `ACTIVA` con rol ESTUDIANTE
- **WHEN** abre `/academico`
- **THEN** hay una petición a `/mf/academico/manifest.json` cuya respuesta lleva `Cache-Control: no-cache`
- **AND** el documento contiene un `<script type="module">` cuyo `src` es el `entry` del manifiesto y cuyo `integrity` es igual al `integrity` del manifiesto
- **AND** la respuesta del `entry` lleva `Cache-Control` con `immutable`
- **AND** hay exactamente un elemento `mf-academico` en el documento

#### Scenario: [FE-010] Si el script de entrada falla o no define el elemento, no se monta
- **Nivel**: servicio
- **GIVEN** el cargador del shell con un manifiesto válido de `academico`
- **WHEN** el `<script>` insertado emite `error` (fallo de red o de integridad), o carga pero `customElements.whenDefined('mf-academico')` no se cumple en 10 s (reloj simulado)
- **THEN** en cada caso el shell muestra "Módulo no disponible"
- **AND** no crea ningún elemento `mf-academico`
- **AND** no inserta un segundo `<script>` para ese módulo en el mismo montaje
- **AND** en el caso del plazo, antes de los 10 s no muestra "Módulo no disponible"

#### Scenario: [FE-011] Un manifiesto inválido o un elemento ya definido no inserta ningún script
- **Nivel**: servicio
- **GIVEN** el cargador del shell
- **WHEN** `/mf/academico/manifest.json` responde 404, o un JSON cuyo `entry` no cumple la lista blanca de `contracts/manifiesto.md` (por ejemplo `https://otro.example/x.js`, `//otro.example/mf/academico/a.3f2a1c9b.js`, `/mf/biblioteca/a.3f2a1c9b.js`, `/mf/academico/../biblioteca/a.3f2a1c9b.js`, `/mf/academico/%2e%2e/biblioteca/a.3f2a1c9b.js`, `/mf/academico\..\biblioteca\a.3f2a1c9b.js`, `/mf/academico/a.js` sin hash o `/mf/academico/a.3f2a1c9b.js?x=1`), o cuyo `integrity` no es `sha384-` con 64 caracteres en base64, o cuyo `elemento` no es `mf-academico`; o el manifiesto es válido pero `customElements.get('mf-academico')` ya existe antes de que el shell inserte el script de `academico` (lo definió otro código)
- **THEN** en cada caso el shell muestra "Módulo no disponible"
- **AND** no inserta ningún `<script>` ni crea ningún elemento `mf-academico`
- **AND** con el manifiesto válido `entry` `/mf/academico/mf-academico.3f2a1c9b.js` y el elemento sin definir, sí inserta el `<script>`; lo mismo con un hash en base64url, `entry` `/mf/academico/mf-academico.Bk_3x9-Q.js` (controles positivos)

#### Scenario: [FE-012] Una ruta inexistente bajo /mf/ responde 404
- **Nivel**: aceptacion
- **WHEN** se piden `/mf/academico/no-existe.js`, `/mf/biblioteca/no-existe/manifest.json`, `/mf/otro/manifest.json` y `/mf/otro/x.3f2a1c9b.js`
- **THEN** todas las respuestas son 404
- **AND** ninguna lleva `Content-Type: text/html` ni el contenido del `index.html` del shell o del módulo

### Requisito: Rutas y un solo historial
`/academico`, `/biblioteca` y sus rutas profundas DEBEN servir el shell, que monta el módulo; shell y módulos DEBEN compartir un único historial.

#### Scenario: [FE-013] Una ruta profunda carga el shell y monta el módulo
- **Nivel**: aceptacion
- **GIVEN** una sesión `ACTIVA` con rol ESTUDIANTE
- **WHEN** abre directamente `/biblioteca/una/ruta/profunda` en una pestaña nueva
- **THEN** la respuesta del documento es el `index.html` del shell
- **AND** se monta un elemento `mf-biblioteca`
- **AND** `location.pathname` sigue siendo `/biblioteca/una/ruta/profunda` (sin redirección)

#### Scenario: [FE-014] Shell y módulos comparten un solo historial
- **Nivel**: aceptacion
- **GIVEN** una sesión `ACTIVA` con rol ESTUDIANTE en `/academico`
- **WHEN** navega dentro de `mf-academico` a una subruta, después a Biblioteca desde el menú del shell, y pulsa "Atrás" dos veces
- **THEN** cada navegación añade exactamente una entrada a `history.length`
- **AND** tras el primer "Atrás" la URL es la subruta de `/academico` y hay un `mf-academico` montado que la muestra
- **AND** tras el segundo "Atrás" la URL es `/academico`

### Requisito: Contrato del shell en el navegador
El shell DEBE exponer `window.__shell` antes de cargar módulos, protegido contra la sustitución accidental (no aísla módulos maliciosos, ADR-0015), y DEBE montar cada módulo en un elemento nuevo que muestra datos solo con sesión.

#### Scenario: [FE-015] window.__shell existe antes de cargar módulos y no se sustituye por accidente
- **Nivel**: servicio
- **GIVEN** el shell arrancado con una sesión `ACTIVA`
- **WHEN** el cargador inserta el primer `<script>` de un módulo
- **THEN** en ese momento `window.__shell` ya expone `authFetch`, `getCsrfToken`, `getSession`, `onSessionEvent` y `logout`
- **AND** asignar `window.__shell = {}` o `window.__shell.getSession = () => null` no cambia el objeto ni sus funciones, y `Object.isFrozen(window.__shell)` es `true`

#### Scenario: [FE-016] Sin sesión, un módulo montado no muestra datos del usuario
- **Nivel**: aceptacion
- **GIVEN** una sesión `ACTIVA` con rol ESTUDIANTE y `mf-academico` mostrando el nombre del usuario
- **WHEN** el shell publica `session:ended` (por ejemplo, un 401 del `bff`)
- **THEN** `window.__shell.getSession()` devuelve `null`
- **AND** el `shadowRoot` de `mf-academico` deja de contener el nombre del usuario antes de que el shell navegue a `/sso`
- **AND** la pestaña termina en `/sso`

#### Scenario: [FE-017] Cada montaje crea un elemento nuevo
- **Nivel**: servicio
- **GIVEN** el shell con `academico` y `biblioteca` permitidos
- **WHEN** navega a `/academico`, después a `/biblioteca` y otra vez a `/academico`
- **THEN** el segundo `mf-academico` es un nodo distinto del primero y el primero ya no está conectado al documento
- **AND** solo hay un `<script>` de `academico` en el documento
- **AND** el elemento retirado ha cancelado su suscripción de `onSessionEvent`

#### Scenario: [FE-021] Si GET /bff/session falla al arrancar, el shell no monta nada
- **Nivel**: servicio
- **GIVEN** el shell arrancando en `/academico`
- **WHEN** `GET /bff/session` responde 500 o falla la red
- **THEN** el shell muestra un mensaje genérico con "Reintentar"
- **AND** no pide ningún `manifest.json`, no crea ningún elemento `mf-*` y no navega a otra ruta
- **AND** si en cambio responde 401, el shell navega a `/sso` sin pedir ningún `manifest.json`

### Requisito: Aislamiento de los módulos montados
Cada módulo DEBE renderizar en su `shadowRoot`, incluidos sus diálogos, y la composición NO DEBE requerir relajar `script-src`.

#### Scenario: [FE-022] Ningún nodo de un módulo queda fuera de su shadowRoot
- **Nivel**: aceptacion
- **GIVEN** una sesión `ACTIVA` con rol ESTUDIANTE y el shell cargado en `/`
- **WHEN** abre `/academico` y «Mis calificaciones», y en `/biblioteca` busca, reserva y cancela un libro
- **THEN** `mf-academico` y `mf-biblioteca` tienen `shadowRoot` abierto, su contenido está dentro de él y el elemento no tiene hijos fuera
- **AND** los hijos de `document.body` y los `<style>` de `document.head` son los mismos antes y después del recorrido

#### Scenario: [FE-023] La composición no produce violaciones de la CSP
- **Nivel**: aceptacion
- **GIVEN** una sesión `ACTIVA` con rol ESTUDIANTE
- **WHEN** recorre `/`, `/academico`, una subruta de `/academico`, `/biblioteca` y una subruta de `/biblioteca`
- **THEN** no se dispara ningún evento `securitypolicyviolation`
- **AND** la cabecera `Content-Security-Policy` del documento tiene `script-src` sin `'unsafe-inline'` ni `'unsafe-eval'`
- **AND** tiene `style-src` exactamente `'self' 'unsafe-inline'` e `img-src` exactamente `'self' blob: data:` (ningún origen ajeno ni comodín)

### Requisito: Excepciones por ruta conservando la sesión
`/sso` y `/admin` DEBEN ser documentos propios a los que se llega por navegación de documento, y la sesión NO DEBE cambiar al ir y volver.

#### Scenario: [FE-018] Ir a /admin y volver conserva la sesión
- **Nivel**: aceptacion
- **GIVEN** una sesión `ACTIVA` con rol ADMIN en `/`
- **WHEN** pulsa "Administración" en el menú y después vuelve a `/` desde `/admin`
- **THEN** cada cambio es una navegación de documento y `/admin` lo sirve `mf-admin` sin pedir credenciales
- **AND** al volver, el shell muestra el menú del ADMIN sin pasar por `/sso`
- **AND** la cookie `__Host-sid` es la misma en todo el recorrido y no se publica `session:ended`

#### Scenario: [FE-019] Un estudiante en /admin recibe sin acceso del servidor de mf-admin
- **Nivel**: aceptacion
- **GIVEN** una sesión `ACTIVA` con rol ESTUDIANTE
- **WHEN** navega a `/admin`
- **THEN** el documento que responde `mf-admin` muestra "Sin acceso" y no contiene datos de usuarios
- **AND** no hay ninguna respuesta 200 de `/graphql/admin`
- **AND** al volver a `/`, `GET /bff/session` sigue respondiendo 200

#### Scenario: [FE-020] Tras el login en /sso, el shell muestra el menú sin pedir credenciales otra vez
- **Nivel**: aceptacion
- **GIVEN** un ESTUDIANTE que completa contraseña y segundo factor en `/sso`
- **WHEN** `mf-sso` lo lleva a `/`
- **THEN** la llegada a `/` es una navegación de documento que sirve el shell
- **AND** el shell muestra el menú del ESTUDIANTE sin volver a pedir credenciales y publica `session:started`
