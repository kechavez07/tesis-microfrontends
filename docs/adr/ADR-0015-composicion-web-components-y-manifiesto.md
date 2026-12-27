# ADR-0015: Composición con Web Components y manifiesto para Académico y Biblioteca; SSO y Administración por ruta

- **Estado:** aceptado
- **Fecha:** 2026-12-07 (decisiones de la persona responsable del 7-dic sobre el informe del spike #52)
- **Decisiones afectadas:** D2 (amplía el mismo origen con `/mf/<nombre>/`), D3 (contrato del shell sin Module Federation, con puente del historial), D4 (eventos de sesión en el montaje). Cierra el pendiente **S2** (carga de remotos y Next.js).
- **Diagramas afectados:** 2 (contenedores: `shell` carga custom elements; `static-*` bajo `/mf/<nombre>/`), 4 (propagación de sesión: `<mf-biblioteca>` dentro del shell) y 10 (despliegue: rutas del borde) de `docs/arquitectura/arquitectura_diagramas_tesis.md`.
- **Evidencia:** spike S2, issue #52, informe en https://github.com/kechavez07/tesis-microfrontends/issues/52#issuecomment-7497847871 (veredicto **sí**: React 19 `<mf-academico>` y Angular Elements standalone/zoneless `<mf-biblioteca>` en el shell bajo la CSP real de `infra/edge/Caddyfile`, 0 violaciones, sonda conjunta 25/25).
- **Cambio SDD:** `openspec/changes/composicion-web-components/`.

## Contexto

El shell (React + Vite) debe componer en tiempo de ejecución módulos de stacks distintos: Académico (React), Biblioteca (Angular), Administración (Next.js con SSR) y SSO (React, usado antes de que exista sesión). D2 exige un solo origen y la CSP del borde exige `script-src 'self'` sin `unsafe-inline` ni `unsafe-eval` (R15). El diagrama 0 dejaba pendiente de S2 el mecanismo de carga (Module Federation, Native Federation o single-spa) y la compatibilidad de Next.js.

## Decisión

1. **Académico y Biblioteca son custom elements** (`<mf-academico>`, `<mf-biblioteca>`) que el shell monta en `/academico*` y `/biblioteca*`. Cada uno publica un manifiesto (`contracts/manifiesto.md`). **SSO y Administración van por ruta**: `/sso` es una aplicación propia (se usa antes de la sesión) y `/admin` es una zona de Next.js (Multi-Zones, `basePath: '/admin'`). Ambas cumplen `contracts/shell-api.md` con su propio adaptador, como excepción explícita a R3, y se alcanzan por navegación de documento, no por el historial del shell.
2. **Ruta de activos `/mf/<nombre>/`.** Cada módulo montado se sirve desde `/mf/<nombre>/` con un solo JS de entrada con hash en el nombre (`immutable`) y un `manifest.json` sin caché (`no-cache`) con `entry` e `integrity` SHA-384. Esta ruta pública entra en R2 a través de este ADR: el mismo origen pasa a ser `/`, `/sso`, `/admin`, `/academico`, `/biblioteca`, `/mf/{academico,biblioteca}/`, `/bff/*` y `/graphql/{admin,academico,biblioteca}`. Una ruta inexistente bajo `/mf/<nombre>/`, incluido un `manifest.json` ausente, responde 404 y nunca el `index.html`.
3. **El shell sirve las rutas de los módulos montados.** `/academico`, `/biblioteca` y todas sus rutas profundas devuelven el `index.html` del shell; el borde ya no las envía a `static-academico` ni a `static-biblioteca`.
4. **Carga con integridad.** El shell lee `/mf/<nombre>/manifest.json`, lo valida (fallo cerrado) e inserta `<script type="module" src="<entry>" integrity="<integrity>">`. Solo pide el manifiesto y el script de los módulos que permiten los roles de la sesión.
5. **Shadow DOM abierto.** Cada elemento renderiza en su `shadowRoot`; sus modales, diálogos y capas se renderizan dentro de ese `shadowRoot`, nunca en `document.body`. React aplica sus estilos con `adoptedStyleSheets`; Angular, con `ViewEncapsulation.ShadowDom`.
6. **Un solo historial.** El shell instala un puente (`historyBridge`) antes de cargar cualquier módulo: envuelve `history.pushState` y `history.replaceState` y, tras cada llamada, emite un `popstate`, para que el router del shell y el del módulo vean la misma URL. Una navegación hecha durante ese despacho no emite un `popstate` anidado; al terminar, si `location.href` cambió, se emite un único `popstate` extra (PR #191, #196; detalle en `contracts/shell-api.md`). El shell manda en el prefijo; cada módulo, en sus subrutas (React: `basename` `/academico`; Angular: rutas declaradas desde `/` con prefijo `biblioteca` y un comodín `**` con un componente vacío para las URL que no son suyas).
7. **Montaje nuevo cada vez.** En cada montaje el shell crea un elemento nuevo con `document.createElement` y retira el anterior; nunca reinserta un nodo ya desmontado. Cada módulo se suscribe a `onSessionEvent` al conectarse y, sin sesión (`getSession() === null`), no muestra datos del usuario.
8. **Dependencias duplicadas aceptadas.** Cada módulo empaqueta su React o su Angular y su router (~67 kB gzip de más medidos en el spike). No se comparten.
9. **`style-src 'unsafe-inline'` es un riesgo aceptado** (ver «Riesgo aceptado»). `script-src` sigue siendo `'self' 'wasm-unsafe-eval'`, sin `unsafe-inline` ni `unsafe-eval`.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Module Federation (Webpack/Rspack o `@module-federation/vite`) | Mezcla de Angular, React y Next.js: cada stack necesita su plugin y su versión del runtime de federación, y Next.js con SSR no encaja en un remoto. Compartir dependencias exige negociar versiones en tiempo de ejecución entre stacks; el `remoteEntry` no lleva SRI de forma nativa y los fragmentos cargados por `import()` tampoco (R15). |
| Native Federation (import maps) | Exige import maps; con la CSP estricta un import map en línea necesita nonce o hash por despliegue, lo que abre `script-src` o complica el borde. |
| single-spa | Añade un orquestador y su ciclo de vida propio sobre un problema que los custom elements resuelven con el estándar del navegador; sigue necesitando import maps o SystemJS para cargar. |
| Distribución por rutas para todos los módulos | Incumple la composición «en tiempo de ejecución» del objetivo de la tesis y duplica el contrato del shell en cada aplicación (cada una con su adaptador, como hoy solo SSO y Administración). |
| Compartir React y el router entre shell y módulos | Ahorra ~67 kB gzip, pero obliga a import maps (abrir la CSP) o a acoplar versiones entre equipos. |
| Biblioteca por ruta (plan alternativo de #53) | Solo se adoptaba si el spike daba veredicto negativo para Angular Elements; dio **sí**. |
| Shadow DOM cerrado | No añade seguridad (todo módulo tiene los privilegios del shell, OWASP) y dificulta las pruebas de aceptación. |
| Light DOM con prefijos CSS | Fugas de estilos entre stacks; los modales en `document.body` escapan del módulo. |

## Riesgo aceptado: `style-src 'unsafe-inline'`

- **Motivo:** Angular con `ViewEncapsulation.ShadowDom` inserta elementos `<style>` en tiempo de ejecución; sin `'unsafe-inline'` (o un nonce) la CSP los bloquea. React no lo necesita (usa `adoptedStyleSheets`), pero la CSP es una sola para el documento del shell.
- **Impacto:** un atacante que ya pueda inyectar HTML podría inyectar CSS (exfiltración por selectores, *defacement*). No permite ejecutar scripts: `script-src` sigue estricto.
- **Mitigación:** `script-src 'self' 'wasm-unsafe-eval'` sin `unsafe-inline`; `connect-src 'self'`, `img-src 'self' blob: data:` y `form-action 'self'` (tal como están en la CSP de `infra/edge/Caddyfile`): la exfiltración por CSS hacia un origen ajeno queda bloqueada; ningún módulo inserta HTML sin sanear, comprobado por lint (prohibidos `dangerouslySetInnerHTML` en React y `bypassSecurityTrust*` en Angular); sin CDN (R15).
- **Lo que la CSP no cubre:** la exfiltración por CSS **hacia el mismo origen** (`background: url(/ruta?x=…)` con selectores de atributo) sí está permitida por `img-src 'self'`; el valor llegaría a los registros del borde o de un estático. Por eso la defensa principal es no inyectar HTML sin sanear (lint) y que R11 prohíba registrar valores sensibles.
- **Mejora futura:** nonce por respuesta con `ngCspNonce` (o el token `CSP_NONCE`) en el `index.html` del shell, servido con una CSP con `nonce-…` generada por el borde, y retirar `'unsafe-inline'`.
- **Tesis:** este riesgo se declara en la sección de Limitaciones.

## Límite de la integridad (SRI)

`integrity` protege contra un archivo corrupto, una caché intermedia que sirva un JS viejo y un despliegue mezclado (manifiesto nuevo con JS viejo o al revés): el navegador no ejecuta un script cuyo hash no coincide. **No protege contra quien pueda escribir en el servidor estático**: ese atacante cambia a la vez el JS y el `manifest.json`. El manifiesto viaja por el mismo origen y canal TLS que el script; firmarlo queda como trabajo futuro.

## Consecuencias

- **Contratos:** `contracts/manifiesto.md` (nuevo): registro de módulos del shell y formato de `manifest.json`. `contracts/shell-api.md`: sin Module Federation; `window.__shell` congelado; `getSession` reactivo; montaje nuevo; puente del historial; excepciones de `/sso` y `/admin`.
- **Escenarios:** [FE-002] modificado, [SES-010] precisado, [FE-009]–[FE-023] nuevos (cambio `composicion-web-components`). [FE-005] sigue valiendo: `/mf/<nombre>/*` son activos estáticos.
- **Borde (`infra`, #55):** `handle_path /mf/academico/*` → `static-academico`, `handle_path /mf/biblioteca/*` → `static-biblioteca`; `/academico*` y `/biblioteca*` al shell; `/sso*` a `static-sso` y `/admin*` a `mf-admin-next` sin cambios. `nginx.conf` de cada estático: `try_files $uri =404`, `manifest.json` `no-cache`, entrada con hash `immutable`.
- **Imágenes:** los Dockerfiles de `mf-academico` y `mf-biblioteca` compilan en modo librería (un solo JS, sin fragmentos) y generan `manifest.json` con el SHA-384 del JS.
- **Código:** cargador, validación del manifiesto y `historyBridge` en el shell; `packages/shell-contract` con los tipos; el código del spike no se reutiliza tal cual.
- **Documentación:** R2 del `CLAUDE.md` raíz añade `/mf/{academico,biblioteca}/` y «Pendientes» marca S2 como decidido (coordinador); `apps/shell`, `apps/mf-academico` y `apps/mf-biblioteca` dejan de citar Module Federation y la base `/<módulo>/` (sus roles, en #56, #58 y #89).
- **Riesgos residuales:** los módulos montados son **código de confianza con el mismo privilegio que el shell**: corren en el mismo realm, así que pueden parchear `fetch`, leer el CSRF de `getCsrfToken`, llamar a `authFetch` contra el endpoint de otro módulo y leer el `shadowRoot` abierto de otro módulo. Congelar `window.__shell` impide sustituirlo por accidente; no aísla módulos maliciosos. Lo que sí se exige: si `customElements.get(elemento)` ya existe antes de que el shell inserte el script del módulo, el shell no monta y muestra «Módulo no disponible» (fallo cerrado, [FE-011]). Aislar módulos no confiables exigiría `iframe` con otro origen, incompatible con D2; queda fuera del alcance. `style-src 'unsafe-inline'` (arriba); SRI no cubre un servidor estático comprometido; ~67 kB gzip por módulo; el `popstate` sintético depende de que los routers lo traten como cualquier otro (comprobado en el spike con React Router y el router de Angular, y fijado con [FE-014]).
