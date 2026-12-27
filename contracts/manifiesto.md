# Contrato: registro de módulos del shell y `manifest.json` (ADR-0015)

Define qué módulos conoce el shell, cómo publica cada módulo montado su script de entrada y cómo lo carga el shell. Lo implementan el shell (`apps/shell`), `mf-academico`, `mf-biblioteca` y sus imágenes (`apps/*/Dockerfile`, `apps/*/nginx.conf`). Los tipos viven en `packages/shell-contract`.

## Registro de módulos (compilado en el shell)

El shell lleva el registro en su propio código. Los roles **no** vienen del manifiesto: un módulo no decide quién puede cargarlo.

| `nombre` | Tipo | Prefijo | Elemento | Roles | Origen |
|---|---|---|---|---|---|
| `academico` | `elemento` | `/academico` | `mf-academico` | `ESTUDIANTE`, `DOCENTE` | `/mf/academico/manifest.json` |
| `biblioteca` | `elemento` | `/biblioteca` | `mf-biblioteca` | `ESTUDIANTE`, `DOCENTE` | `/mf/biblioteca/manifest.json` |
| `admin` | `ruta` | `/admin` | — | `ADMIN` | Zona Next.js (`mf-admin-next`); enlace de documento en el menú |
| `sso` | `ruta` | `/sso` | — | público | Aplicación por ruta (`static-sso`); destino de `session:ended` |

- El menú ([FE-003]) muestra los módulos cuyos roles cruzan con `getSession().roles`.
- Para un módulo `elemento` no permitido, el shell no pide su manifiesto ni su script y muestra «Sin acceso» ([FE-002]). Ocultar en la UI no es la autorización: la decide cada backend (R4).
- Un módulo `ruta` se abre con navegación de documento (`<a href>` o `location.assign`), nunca con `history.pushState`. «Sin acceso» en `/admin` lo decide el servidor de `mf-admin` ([FE-019]).

## `manifest.json`

Ruta: `/mf/<nombre>/manifest.json`. `Content-Type: application/json`, `Cache-Control: no-cache`.

```json
{
  "nombre": "academico",
  "elemento": "mf-academico",
  "entry": "/mf/academico/mf-academico.3f2a1c9b.js",
  "integrity": "sha384-<base64 de 64 caracteres>"
}
```

| Campo | Regla |
|---|---|
| `nombre` | Igual al `nombre` del registro. |
| `elemento` | Igual al `Elemento` del registro; nombre de custom element válido con prefijo `mf-`. |
| `entry` | Lista blanca, no lista negra: cumple `^/mf/<nombre>/[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{8,}\.js$` (con `<nombre>` literal del registro; el hash va en el alfabeto base64url que usan Vite/Rollup y Angular, no solo hexadecimal) **y** `new URL(entry, location.origin)` tiene `origin === location.origin` y `pathname === entry`. Así se rechazan, entre otros, `..`, `%2e%2e`, `\`, `//`, `?`, `#`, subdirectorios, otro `<nombre>` y cualquier esquema. |
| `integrity` | `sha384-` seguido del SHA-384 en base64 del archivo `entry` tal como se sirve (`^sha384-[A-Za-z0-9+/]{64}$`). |

Campos desconocidos se ignoran. Lo genera la imagen del módulo después de compilar, a partir del archivo resultante; no se escribe a mano.

## Publicación (`static-<nombre>`)

- El módulo se compila en **modo librería** en **un solo JS**: sin `import()` dinámico ni fragmentos, porque los scripts cargados por `import()` no llevan `integrity`. Imágenes y fuentes, si las hay, van bajo `/mf/<nombre>/` con hash en el nombre.
- Nombre publicado de la entrada: `<elemento>.<hash>.js`, con **punto** antes del hash (por ejemplo `mf-academico.BkL3x9aQ.js`). Vite y Angular nombran por defecto con guion (`index-BkL3x9aQ.js`, `main-BkL3x9aQ.js`), que no cumple la lista blanca: Vite se configura con `build.rollupOptions.output.entryFileNames: '[name].[hash].js'` y, si el compilador no lo permite (Angular), el paso de la imagen que genera `manifest.json` copia el archivo con ese nombre antes de calcular el SHA-384.
- El JS registra su elemento con `customElements.define` solo si no está definido.
- Caché: `manifest.json` → `no-cache`; archivos con hash → `public, max-age=31536000, immutable`.
- Una ruta inexistente bajo `/mf/<nombre>/`, incluido un `manifest.json` ausente, responde **404**; nunca el `index.html` ni otro archivo de respaldo ([FE-012]).
- Sin CDN; versiones fijadas (R15).

## Carga (shell)

1. Resuelve el prefijo de la URL en el registro. Sin sesión `ACTIVA` no carga nada ([FE-008], [FE-021]).
2. Si el rol no lo permite: «Sin acceso», sin peticiones a `/mf/<nombre>/` ([FE-002]).
3. Pide `/mf/<nombre>/manifest.json` (`cache: 'no-cache'`) una vez por documento. Si la respuesta no es 200 o el manifiesto no cumple la tabla anterior: «Módulo no disponible», sin insertar script (fallo cerrado, [FE-011]).
4. Si el shell todavía no ha insertado el script de ese módulo en este documento y `customElements.get(elemento)` **ya existe**, otro código definió el elemento: «Módulo no disponible», sin insertar el script ni crear el elemento (fallo cerrado, obligatorio, [FE-011]). Si no existe, inserta una vez por documento `<script type="module" src="<entry>" integrity="<integrity>">` en `document.head`. Si el script falla (red o integridad): «Módulo no disponible», sin crear el elemento ni reintentar en bucle ([FE-010]).
5. Espera a `customElements.whenDefined(elemento)` con un plazo de **10 s**. Si vence: «Módulo no disponible», sin crear el elemento ([FE-010]). Si se cumple, monta un elemento nuevo ([FE-017], `contracts/shell-api.md`).

## Límite de la integridad

SRI protege contra corrupción, cachés con versiones viejas y despliegues mezclados. No protege contra quien pueda escribir en el servidor estático, que cambiaría a la vez el JS y el manifiesto (ADR-0015).
