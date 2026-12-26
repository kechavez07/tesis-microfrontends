# Contrato: API del shell para los microfrontends (D3, D4)

Todos los MFE dependen de esta interfaz y de nada más del shell. No hay Module Federation ni módulo `shell/api` (ADR-0015): `mf-academico` y `mf-biblioteca` son custom elements que el shell monta y que leen la interfaz de `window.__shell`; `mf-sso` y `mf-admin` van por ruta y la cumplen con su propio adaptador (ver «Excepciones por ruta»). Los tipos se publican en `packages/shell-contract`; la carga de los módulos, en `contracts/manifiesto.md`.

```ts
interface ShellApi {
  /** fetch con credentials:'include' y X-CSRF-Token añadido. Lanza SessionEndedError ante 401. */
  authFetch(input: RequestInfo, init?: RequestInit): Promise<Response>;
  /** Token anti-CSRF de la sesión activa. Vive solo en memoria. Nunca es un JWT. */
  getCsrfToken(): string | null;
  /** Perfil y roles de la sesión activa (de GET /bff/session). Reactivo: devuelve siempre el estado actual. */
  getSession(): { usuarioId: string; nombre: string; roles: Rol[] } | null;
  /** Suscripción a eventos de sesión de esta pestaña y de las demás. Devuelve una función para cancelar. */
  onSessionEvent(handler: (e: SessionEvent) => void): () => void;
  /** Cierra la sesión: POST /bff/auth/logout y publica session:ended. */
  logout(): Promise<void>;
}

type Rol = 'ESTUDIANTE' | 'DOCENTE' | 'ADMIN'; // ADR-0022

type SessionEvent =
  | { type: 'session:started'; roles: Rol[] }
  | { type: 'session:ended'; reason: 'logout' | 'expired' | 'revoked' };
```

## Reglas

- Canal `BroadcastChannel('auth')`. Solo transporta eventos, nunca credenciales.
- Al recibir `session:ended`, cada MFE limpia su estado en memoria y cachés de Apollo; el shell redirige a `/sso`.
- Toda llamada de datos usa `POST /graphql/<módulo>` (`admin`, `academico` o `biblioteca`) con `Content-Type: application/json`. Cada MFE usa solo el endpoint de su módulo; no hay consultas entre módulos (ADR-0011). Un módulo desconocido devuelve 404.
- 401 del `bff` significa "sesión terminada" (el `bff` nunca devuelve 200 con `UNAUTHENTICATED`). 403 significa "CSRF u Origin inválido", "rol insuficiente" o "sesión pendiente de enrolamiento"; nunca es fin de sesión: `authFetch` no lanza `SessionEndedError` ni se publica `session:ended`.

## `window.__shell` (ADR-0015, FE-015)

- El shell define `window.__shell` antes de insertar el script de cualquier módulo, con `Object.defineProperty` (`writable: false`, `configurable: false`) y el objeto congelado (`Object.freeze`). Esto impide sustituirlo por accidente; no aísla módulos maliciosos: los módulos son código de confianza que corre en el mismo realm que el shell (ADR-0015, «Riesgos residuales»).
- Un módulo lee `window.__shell` al conectarse. Si no existe, no muestra datos ni hace peticiones (fallo cerrado).
- Al arrancar, el shell llama a `GET /bff/session`: 200 `ACTIVA` → monta; 200 `PENDIENTE_ENROLAMIENTO` o 401 → `/sso`; cualquier otro error o fallo de red → mensaje genérico con «Reintentar», sin montar módulos ni pedir manifiestos y sin redirigir (FE-021).

## Sesión reactiva y montaje (ADR-0015, FE-016, FE-017)

- `getSession()` devuelve el estado actual en cada llamada; ningún módulo guarda una copia tomada al montar como fuente de verdad. Tras `session:ended` devuelve `null` antes de que se avise a los suscriptores.
- Cada módulo, en `connectedCallback`, lee `getSession()` y se suscribe con `onSessionEvent`; en `disconnectedCallback` cancela la suscripción y desmonta su aplicación. Con `getSession() === null` no muestra datos del usuario.
- `onSessionEvent` entrega los eventos de la propia pestaña (el shell llama a los suscriptores directamente) y los de otras pestañas (`BroadcastChannel('auth')`).
- En cada montaje el shell crea un elemento nuevo con `document.createElement(<elemento>)` y retira el anterior; nunca reinserta un nodo ya desmontado. El script de un módulo se inserta una sola vez por documento.
- Cada módulo renderiza en su `shadowRoot` abierto, incluidos sus modales, diálogos y capas; no añade nodos a `document.body` ni estilos a `document.head` (FE-022).

## Historial (ADR-0015, FE-013, FE-014)

- Hay un solo historial. Antes de cargar cualquier módulo, el shell instala `historyBridge`: envuelve `history.pushState` y `history.replaceState` y, tras cada llamada, emite un `PopStateEvent('popstate', { state })` en `window`. Una llamada hecha mientras se despacha ese `popstate` cambia la URL pero no emite un `popstate` anidado; cuando el despacho termina, si `location.href` es distinta de la anunciada, se emite **un único** `popstate` extra con `history.state`, para que los listeners que ya corrieron vean la ruta final. Nunca más de uno por llamada, aunque un listener vuelva a navegar (sin bucles), y ninguno si la URL no cambió. La instalación es idempotente.
- El shell manda en el prefijo (`/academico`, `/biblioteca`); cada módulo, en sus subrutas, con su router normal sobre la History API: React con `basename` `/academico`; Angular con `APP_BASE_HREF` `/`, rutas declaradas desde `/` con el prefijo `biblioteca` y un comodín `**` con un componente vacío para las URL que no son suyas. Ningún módulo envuelve `history` ni llama a una API de navegación del shell.
- `/academico`, `/biblioteca` y sus rutas profundas sirven el `index.html` del shell; al cargarlas directamente, el shell monta el módulo y este muestra la subruta sin cambiar la URL.

## Excepciones por ruta: `/sso` y `/admin` (ADR-0015, FE-018–FE-020)

- `mf-sso` (antes de la sesión) y `mf-admin` (Next.js, Multi-Zones con `basePath: '/admin'`) son documentos propios: no cargan el shell ni tienen `window.__shell`. Cumplen este contrato con su propio adaptador, como excepción explícita a R3: misma cookie, `X-CSRF-Token` en memoria, 401 → `session:ended` por `BroadcastChannel('auth')` y navegación a `/sso`, sin tokens ni `localStorage` (R1).
- El shell y los módulos llegan a ellas con navegación de documento, nunca con `history.pushState`. La sesión no cambia al ir y volver: la cookie `__Host-sid` es la misma y el shell vuelve a leer `GET /bff/session` al cargarse.
- «Sin acceso» en `/admin` lo decide el servidor de `mf-admin` a partir de `GET /bff/session`, sin datos de administración en la respuesta.

## Sesión pendiente de enrolamiento (FE-008)

`GET /bff/session` puede responder `estado: "PENDIENTE_ENROLAMIENTO"` (`contracts/openapi/bff-auth.yaml` 0.2.0, ADR-0016): el usuario superó contraseña y TOTP, pero aún debe aceptar las condiciones y registrar el rostro.

- En ese estado el shell no monta ningún MFE de dominio (`mf-admin`, `mf-academico`, `mf-biblioteca`), no pide su `manifest.json` ni su script de `/mf/<nombre>/` (`contracts/manifiesto.md`), no llama a `/graphql/*` y lleva al usuario a `/sso`, venga de la ruta que venga.
- `getSession()` devuelve `null` mientras la sesión no esté en `ACTIVA`, y no se publica `session:started` hasta entonces.
- `mf-sso` completa el flujo con `GET /bff/auth/condiciones`, `POST /bff/auth/condiciones/aceptacion` y `POST /bff/auth/face/enroll*`. Tras un enrolamiento correcto (201, cookie y `csrfToken` regenerados), el shell vuelve a leer `GET /bff/session`, guarda el `csrfToken` nuevo y, ya en `ACTIVA`, publica `session:started`.
- Cualquier otra petición en ese estado responde 403. El estado caduca a los 15 min; el 401 siguiente sí es fin de sesión (`session:ended`, `reason: 'expired'`).
- «Mi cuenta» (solo en `ACTIVA`) revoca el consentimiento con `POST /bff/auth/consentimiento/revocacion`; tras el 204 el shell publica `session:ended` con `reason: 'revoked'`.

## Adaptadores por stack

| Stack | Cómo se cumple el contrato |
|---|---|
| React montado (`shell`, `mf-academico`) | `packages/graphql-client` recibe el módulo como parámetro y construye ``HttpLink({ uri: `/graphql/${modulo}`, credentials: 'include' })`` + `setContext` que añade `X-CSRF-Token` (de `window.__shell.getCsrfToken()`) + `onError` que ante 401 llama a `logout`/emite `session:ended`. |
| Angular montado (`mf-biblioteca`) | `HttpInterceptor` funcional con `withCredentials: true` y cabecera `X-CSRF-Token` de `window.__shell.getCsrfToken()`, usado por apollo-angular; ante 401 emite `session:ended`. |
| React por ruta (`mf-sso`) | Adaptador propio con la misma forma que `ShellApi` (tipos de `packages/shell-contract`): CSRF en memoria, `credentials: 'include'`, solo `/bff/auth/*` y `/bff/session`. Tras el login navega a `/` con navegación de documento. |
| Next.js por ruta (`mf-admin`) | Adaptador propio; cliente igual que React. En SSR, el servidor reenvía la cookie entrante al `bff` por `net-app`; nunca la guarda ni la registra. |
