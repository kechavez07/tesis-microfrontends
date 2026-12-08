# Propuesta: composición con Web Components y manifiesto

- **Issue:** #53 (ola 0). Depende del spike #52 (veredicto **sí**, informe en https://github.com/kechavez07/tesis-microfrontends/issues/52#issuecomment-7497847871) y de #80.
- **ADR:** `docs/adr/ADR-0015-composicion-web-components-y-manifiesto.md` (nuevo). Cierra el pendiente S2.
- **Decisiones que toca:** D2/R2 (añade `/mf/<nombre>/`), D3/R3 (contrato del shell sin Module Federation; excepciones por ruta de `/sso` y `/admin`), D4 (eventos de sesión en el montaje), D7/R15 (CSP y SRI; `style-src 'unsafe-inline'` como riesgo aceptado).

## Problema

1. El mecanismo de carga de remotos estaba pendiente de S2 y `contracts/shell-api.md` y `apps/shell/CLAUDE.md` aún citan Module Federation.
2. [FE-002] describe `/admin` como un remoto que el shell no descarga; con Administración por ruta (Next.js con SSR, ajuste del 4-dic), el shell no interviene en `/admin`.
3. No hay escenarios para el manifiesto, la integridad, el montaje por rol, el historial compartido, las rutas profundas, `window.__shell` ni las excepciones por ruta.
4. El borde envía `/academico*` y `/biblioteca*` a sus estáticos con `handle_path`; con custom elements esas rutas son del shell.

## Alcance

1. ADR-0015 con las decisiones de la persona responsable del 7-dic: Académico y Biblioteca como custom elements con manifiesto; SSO y Administración por ruta; Shadow DOM con modales dentro del `shadowRoot`; `historyBridge`; un JS con hash por módulo y `manifest.json` con SHA-384 sin caché; dependencias duplicadas aceptadas; `style-src 'unsafe-inline'` como riesgo aceptado con nonce como mejora futura; elemento nuevo en cada montaje; router de Angular desde `/` con comodín vacío.
2. `contracts/manifiesto.md` (nuevo) y `contracts/shell-api.md` (sin Module Federation, `window.__shell`, `getSession` reactivo, montaje, historial, excepciones por ruta). `contracts/README.md`.
3. Escenarios: [FE-002] modificado, [SES-010] modificado, [FE-009]–[FE-023] nuevos.
4. Tareas por pieza, incluidos los pendientes de GGA del spike para el shell real: redirigir a `/sso` en `session:ended`, filtrar por rol, `disconnectedCallback`, error si falla `/bff/session`, quitar los interruptores `?dom`, `?styles` y `?sync`.
5. Pendiente S2 marcado como decidido en `docs/arquitectura/arquitectura_diagramas_tesis.md` (sección 0 y «Pendientes»).

## Fuera de alcance

- El Caddyfile y los `nginx.conf` (#55, `infra`), los Dockerfiles (`infra`), el código del shell y de los módulos (#56, #58, #89 y la tarea de `packages/shell-contract`).
- Las pantallas de negocio de Académico, Biblioteca y Administración (#84, #100–#102).
- Quitar `BIBLIOTECARIO` del tipo `Rol` y de [FE-003]: ya está anotado en #84 (capacidades de negocio) y se hace allí para no mezclar temas. El registro de módulos de `contracts/manifiesto.md` ya no lo usa.
- Nonce de CSP para Angular (`ngCspNonce`): mejora futura (ADR-0015).
- Firmar el manifiesto: trabajo futuro (límite de SRI, ADR-0015).
- `CLAUDE.md` raíz (R2 y «Pendientes») y `apps/{shell,mf-academico,mf-biblioteca}/CLAUDE.md`: el hook de propiedad no deja escribirlos al `arquitecto`; el texto exacto va en `design.md` («Documentación fuera de la zona») y lo aplican el coordinador y los roles dueños.

## Escenarios

**Nuevos** (deltas en `specs/`):

| ID | Capacidad | Nivel | Resumen |
|---|---|---|---|
| FE-009 | composicion-frontend | aceptacion | El shell carga el módulo desde su manifiesto con `integrity` |
| FE-010 | composicion-frontend | servicio | Si el script de entrada falla o no define el elemento en 10 s, no se monta |
| FE-011 | composicion-frontend | servicio | Un manifiesto inválido o un elemento ya definido no inserta ningún script |
| FE-012 | composicion-frontend | aceptacion | Una ruta inexistente bajo `/mf/<nombre>/` responde 404, nunca el `index.html` |
| FE-013 | composicion-frontend | aceptacion | Una ruta profunda carga el shell y monta el módulo sin cambiar la URL |
| FE-014 | composicion-frontend | aceptacion | Shell y módulos comparten un solo historial |
| FE-015 | composicion-frontend | servicio | `window.__shell` existe antes de cargar módulos y no se sustituye por accidente |
| FE-016 | composicion-frontend | aceptacion | Sin sesión, un módulo montado no muestra datos del usuario |
| FE-017 | composicion-frontend | servicio | Cada montaje crea un elemento nuevo y el script se inserta una vez |
| FE-018 | composicion-frontend | aceptacion | Ir a `/admin` y volver conserva la sesión |
| FE-019 | composicion-frontend | aceptacion | Un estudiante en `/admin` recibe «sin acceso» del servidor de `mf-admin` |
| FE-020 | composicion-frontend | aceptacion | Tras el login en `/sso`, el shell muestra el menú sin volver a pedir credenciales |
| FE-021 | composicion-frontend | servicio | Si `GET /bff/session` falla al arrancar, el shell no monta nada |
| FE-022 | composicion-frontend | aceptacion | Ningún nodo de un módulo, ni sus diálogos, queda fuera de su `shadowRoot` |
| FE-023 | composicion-frontend | aceptacion | La composición no produce violaciones de la CSP |

**Modificados:** [FE-002] (el rol sin permiso no pide manifiesto ni script de un módulo montado; `/admin` pasa a [FE-019]); [SES-010] (`session:ended` también lo publica el adaptador de `/sso` y `/admin`).

**Existentes que siguen igual:** [FE-001] (los datos siguen yendo al mismo origen), [FE-003] (salvo `BIBLIOTECARIO`, en #84), [FE-004], [FE-005] (`/mf/<nombre>/*` son activos estáticos), [FE-006], [FE-007], [FE-008] (solo cambia la redacción del `remoteEntry`, ver `design.md`), [SES-009].

Ningún ID existente se reutiliza.
