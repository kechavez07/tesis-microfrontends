# Diseño: composición con Web Components y manifiesto

Aplica ADR-0015 con la evidencia del spike #52. El código del spike (commit local `2005428`, `~/spike-s2/`) sirve de referencia, no se reutiliza tal cual: cada pieza se reescribe con TDD.

## Servicios afectados

| Pieza | Qué cambia |
|---|---|
| `apps/shell` | Registro de módulos, cargador por manifiesto con validación y `integrity`, `historyBridge`, `window.__shell` congelado, montaje con elemento nuevo, filtro por rol, «Sin acceso», «Módulo no disponible», error de arranque si falla `GET /bff/session`, `/sso` en `session:ended`. Sin los interruptores del spike (`?dom`, `?styles`, `?sync`). |
| `apps/mf-academico` | Vite en modo librería, un solo JS; `<mf-academico>` con `shadowRoot` abierto, `adoptedStyleSheets`, `BrowserRouter basename="/academico"`, portales dentro del `shadowRoot`; en `disconnectedCallback`, `root.unmount()` y `shadowRoot.replaceChildren()` encolados (`queueMicrotask`), nunca durante un render. |
| `apps/mf-biblioteca` | Angular Elements standalone/zoneless, un solo JS; `ViewEncapsulation.ShadowDom`; `APP_BASE_HREF` `/` con rutas `biblioteca/**` y comodín `**` → componente vacío; contenedor de capas (CDK `OverlayContainer` o equivalente) dentro del `shadowRoot`. |
| `apps/mf-sso` | Sigue por ruta en `/sso`. Adaptador propio del contrato; tras el login, `location.assign('/')`. |
| `apps/mf-admin` | Sigue por ruta en `/admin` (Multi-Zones). Adaptador propio; «Sin acceso» decidido en su servidor; 401 → `session:ended` y `/sso`. |
| `packages/shell-contract` | Tipos `ShellApi`, `Rol`, `SessionEvent`, `Sesion`, `ManifiestoModulo`, constante del canal `auth`. Lo usan el shell, `mf-academico` y `mf-biblioteca` (y los adaptadores de `mf-sso` y `mf-admin`). |
| `infra/edge/Caddyfile` | `handle_path /mf/academico/*` → `static-academico`; `handle_path /mf/biblioteca/*` → `static-biblioteca`; `handle /mf/* { respond 404 }` para cualquier otro nombre; se quitan `handle_path /academico*` y `/biblioteca*` (caen en el `handle` del shell); `/sso*`, `/admin*`, `/internal/*`, `/bff/*`, `/graphql/*` y la CSP no cambian. |
| `apps/*/nginx.conf` | `static-academico` y `static-biblioteca`: `try_files $uri =404` (sin respaldo a `index.html`), `manifest.json` `no-cache`, archivos con hash `immutable`. `static-shell`: respaldo a `index.html` (`no-cache`) para `/`, `/academico*` y `/biblioteca*`. |
| `apps/mf-{academico,biblioteca}/Dockerfile` | Etapa de compilación en modo librería; nombre de la entrada `<elemento>.<hash>.js` (con punto, `contracts/manifiesto.md`); paso que genera `manifest.json` con `openssl dgst -sha384 -binary <entry> \| openssl base64 -A` a partir del archivo final. |

## Flujos

### Arranque y montaje

1. El navegador pide `/academico/x`; el borde lo envía a `static-shell`, que devuelve `index.html`.
2. El shell instala `historyBridge` y define `window.__shell` (congelado).
3. `GET /bff/session`: 200 `ACTIVA` → sigue; 200 `PENDIENTE_ENROLAMIENTO` o 401 → `location.assign('/sso')`; otro error → «Reintentar», sin montar ([FE-021], [FE-008]).
4. Resuelve `/academico` en el registro. Rol no permitido → «Sin acceso» sin peticiones a `/mf/` ([FE-002]).
5. `fetch('/mf/academico/manifest.json', { cache: 'no-cache' })`; valida ([FE-011]).
6. Si el shell aún no insertó el script de `academico` y `customElements.get('mf-academico')` ya existe → «Módulo no disponible», sin montar (fallo cerrado, [FE-011]). Si no existe: inserta `<script type="module" src integrity>` una vez por documento; `error` → «Módulo no disponible» ([FE-009], [FE-010]).
7. `await customElements.whenDefined('mf-academico')` con plazo de 10 s (al vencer, «Módulo no disponible», [FE-010]); `document.createElement('mf-academico')`; retira el elemento anterior y añade el nuevo ([FE-017]).
8. El elemento, en `connectedCallback`, lee `window.__shell.getSession()`, se suscribe a `onSessionEvent` y monta su aplicación en el `shadowRoot` en la subruta actual ([FE-013]).

### Historial

`historyBridge` sustituye `history.pushState` y `history.replaceState` por funciones que llaman a la original y después despachan `new PopStateEvent('popstate', { state })`, con una bandera de reentrada: si un manejador de ese `popstate` vuelve a llamar a `pushState`/`replaceState`, la llamada se ejecuta pero no emite un evento anidado. Al terminar el despacho, si `location.href` cambió respecto a la URL anunciada, se emite un único `popstate` extra con `history.state`, porque los manejadores que corrieron antes de la redirección se quedaron con la ruta vieja (PR #191). Solo uno, aunque un manejador navegue siempre, y ninguno si la URL es la misma. Así el router del shell (prefijo) y el del módulo (subrutas) leen siempre `location`. «Atrás» genera el `popstate` nativo y ambos reaccionan igual ([FE-014]). Instalación idempotente: si ya está instalado, no vuelve a envolver.

### Fin de sesión

`session:ended` (propio, de otra pestaña o por 401): el shell pone la sesión a `null`, avisa a los suscriptores (cada módulo limpia su estado y su caché de Apollo y deja de mostrar datos, [FE-016]) y después `location.assign('/sso')`.

### Excepciones por ruta

`/admin` y `/sso` se alcanzan con `<a href>` o `location.assign`. Al volver a `/`, el shell arranca de nuevo y relee `GET /bff/session`; la cookie no cambia ([FE-018], [FE-020]). `mf-admin` comprueba el rol en su servidor (SSR) con `GET /bff/session` y responde «Sin acceso» sin datos ([FE-019]).

## Contratos

| Contrato | Cambio |
|---|---|
| `contracts/manifiesto.md` (nuevo) | Registro de módulos, formato y validación de `manifest.json`, publicación, carga, límite de SRI. |
| `contracts/shell-api.md` | Sin Module Federation; `window.__shell` congelado y arranque; `getSession` reactivo y `onSessionEvent` en la propia pestaña; montaje nuevo y Shadow DOM; `historyBridge`; excepciones por ruta; adaptadores por stack; `remoteEntry` → `manifest.json` en la sección de `PENDIENTE_ENROLAMIENTO`. La interfaz `ShellApi` no cambia de forma (sin funciones nuevas ni quitadas). |
| `contracts/README.md` | Filas de `shell-api.md` y `manifiesto.md`. |

[FE-008] (cambio `primer-ingreso-y-enrolamiento`, aún sin archivar) decía «no se carga ningún `remoteEntry` ni bundle»; su delta pasa a «ningún `manifest.json` ni script de `/mf/<nombre>/`». Es solo redacción: el comportamiento exigido es el mismo.

## Seguridad

- **CSP:** sin cambios. `script-src 'self' 'wasm-unsafe-eval'` sigue estricto; `style-src 'self' 'unsafe-inline'` e `img-src 'self' blob: data:` tal como están en `infra/edge/Caddyfile` ([FE-023] comprueba las tres). `style-src 'unsafe-inline'` es riesgo aceptado por Angular; la exfiltración por CSS hacia el mismo origen (`url(/ruta?x=…)`) no la bloquea `img-src 'self'` y se mitiga prohibiendo por lint el HTML sin sanear (tareas 15 y 16), con motivo, mitigación y mejora futura (nonce con `ngCspNonce`) en ADR-0015; va a Limitaciones de la tesis.
- **SRI:** `integrity` SHA-384 en cada script de módulo (R15). No protege contra quien escriba en el servidor estático (ADR-0015).
- **Fallo cerrado:** manifiesto inválido, `entry` fuera de la lista blanca, elemento ya definido por otro código, script fallido, plazo de `whenDefined` vencido, `window.__shell` ausente o `GET /bff/session` con error → nada montado ([FE-010], [FE-011], [FE-021]).
- **Mismo origen:** `/mf/{academico,biblioteca}/` entra en R2 por ADR-0015; `entry` solo puede ser un archivo con hash directamente bajo `/mf/<nombre>/` (lista blanca `^/mf/<nombre>/[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{8,}\.js$`, hash en base64url como lo generan Vite/Rollup y Angular, con punto antes del hash, y comprobación con `new URL`, `contracts/manifiesto.md`). El borde responde 404 a cualquier `/mf/*` que no sea de un módulo conocido ([FE-012]).
- **Módulos de confianza:** todos los módulos montados comparten realm y privilegio con el shell; congelar `window.__shell` evita sustituciones accidentales, no aísla código malicioso (ADR-0015, «Riesgos residuales»).
- **Roles en la UI:** el registro del shell solo decide qué se descarga; la autorización real sigue en cada backend (R4).
- **R1:** ningún cambio; `window.__shell` solo expone el CSRF, nunca un token.

## Diagramas afectados

- **2** (contenedores): `shell` «monta custom elements por manifiesto»; `mf-academico` y `mf-biblioteca` como custom elements servidos desde `/mf/<nombre>/`; `mf-sso` y `mf-admin` por ruta.
- **4** (propagación de sesión): `mf-biblioteca` es un elemento dentro del documento del shell; usa `window.__shell` y el interceptor.
- **10** (despliegue): rutas del borde (`/mf/<nombre>/*` a cada `static-*`; `/academico*` y `/biblioteca*` a `static-shell`).
- Sección 0 y «Pendientes que condicionan los diagramas»: S2 decidido por ADR-0015 (actualizadas en este cambio).

La tarea 10 actualiza los diagramas 2, 4 y 10.

## Documentación fuera de la zona del arquitecto

El hook de propiedad no deja al `arquitecto` escribir estos archivos. Texto exacto para quien los aplica:

- **`CLAUDE.md` raíz (coordinador).** R2: «**Mismo origen**: `/`, `/sso`, `/admin`, `/academico`, `/biblioteca`, `/mf/{academico,biblioteca}/` (ADR-0015), `/bff/*`, `/graphql/{admin,academico,biblioteca}`. Sin CORS con credenciales.» R3: «**Los MFE solo llaman a través del contrato del shell** (`contracts/shell-api.md`). Excepción: `/sso` y `/admin` son documentos propios y cumplen el contrato con su propio adaptador (ADR-0015).» «Pendientes»: quitar «carga de remotos y Next.js (S2)» de lo pendiente y añadir a «Ya decididos»: «composición con Web Components y manifiesto para Académico y Biblioteca, SSO y Administración por ruta (ADR-0015)».
- **`apps/shell/CLAUDE.md` (#56).** «Carga de remotos: Module Federation (propuesta, pendiente de S2)» → «Carga de módulos: custom elements por manifiesto con SRI (ADR-0015, `contracts/manifiesto.md`)». Responsabilidad: «Router de nivel superior por prefijo; `/academico` y `/biblioteca` se montan; `/sso` y `/admin` son navegación de documento». Tests obligatorios: añadir «`historyBridge` emite `popstate` sin bucles · manifiesto inválido no inserta script · elemento nuevo en cada montaje».
- **`apps/mf-academico/CLAUDE.md` (#58).** La línea «Ruta pública: `/academico/`. El proxy quita el prefijo…» → «Activos en `/mf/academico/` (Vite en modo librería, `base: '/mf/academico/'`, un solo JS con hash) y `manifest.json` según `contracts/manifiesto.md`. `/academico` y sus subrutas las sirve el shell; el router usa `basename` `/academico`. Healthcheck de nginx en `/healthz`.»
- **`apps/mf-biblioteca/CLAUDE.md` (#89).** La línea «Ruta pública: `/biblioteca/`…» → «Activos en `/mf/biblioteca/` (Angular Elements, un solo JS con hash, `deployUrl` `/mf/biblioteca/`) y `manifest.json` según `contracts/manifiesto.md`. `/biblioteca` y sus subrutas las sirve el shell; el router usa `APP_BASE_HREF` `/`, rutas desde `/` con prefijo `biblioteca` y comodín `**` vacío. Healthcheck de nginx en `/healthz`.» `BIBLIOTECARIO` en «Responsabilidad» lo quita #84.

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Inyección de CSS por `style-src 'unsafe-inline'` | `script-src` estricto; `connect-src 'self'`, `img-src 'self' blob: data:`, `form-action 'self'`; la exfiltración hacia el mismo origen (`url(/ruta?x=…)`) no la corta la CSP: lint que prohíbe `dangerouslySetInnerHTML` y `bypassSecurityTrust*`; nonce como mejora futura (ADR-0015). |
| Servidor estático comprometido cambia JS y manifiesto | Fuera del alcance de SRI; declarado en ADR-0015; firmar el manifiesto como trabajo futuro. |
| Despliegue mezclado (manifiesto nuevo, JS viejo o al revés) | `manifest.json` `no-cache`, JS con hash `immutable`; si no coinciden, SRI bloquea y se muestra «Módulo no disponible» ([FE-010]). |
| Un `nginx` devuelve `index.html` para un JS o manifiesto ausente y el shell lo interpreta | `try_files $uri =404` en los estáticos de módulos ([FE-012]); el shell valida el JSON ([FE-011]). |
| Bucle de `popstate` entre routers | Bandera de reentrada en `historyBridge` y como máximo un `popstate` extra por llamada si la URL cambió durante el despacho; [FE-014] lo fija (`apps/shell/tests/unit/historyBridge.test.ts`). |
| Fuga de estado al reutilizar un elemento desmontado (Angular Elements destruye con retardo) | Elemento nuevo en cada montaje ([FE-017]); desmontaje encolado en React. |
| Un módulo muestra datos tras el logout | `getSession()` reactivo, suscripción en el montaje, limpieza antes de navegar a `/sso` ([FE-016]). |
| Un módulo sustituye `window.__shell` | Propiedad no escribible y objeto congelado ([FE-015]): impide sustituirlo por accidente; no aísla módulos maliciosos (mismo realm, mismo privilegio que el shell), limitación declarada en ADR-0015. |
| Otro código define `mf-<nombre>` antes que el módulo | Si el elemento ya existe antes de insertar el script, «Módulo no disponible» ([FE-011]). |
| El script carga pero nunca define el elemento | Plazo de 10 s en `whenDefined`; al vencer, «Módulo no disponible» ([FE-010]). |
| Peso duplicado (~67 kB gzip por módulo) | Aceptado; medido en el spike; compartir exigiría abrir la CSP. |
| Diálogos de Angular CDK en `document.body` fuera del `shadowRoot` | Contenedor de capas dentro del `shadowRoot` ([FE-022]). |
