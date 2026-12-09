# Diseño: separación desarrollador/tester

## 1. Zonas de escritura

«Pruebas del tester» = integración, contrato y aceptación (más carga y seguridad, que ya eran de `qa-aceptacion`). Las unitarias siguen siendo del desarrollador, así que el TDD por rol se mantiene con `tests/unit/`.

| Rol | Escribe | Excluido de su zona |
|---|---|---|
| `tester` (antes `qa-aceptacion`) | `tests/**`, `apps/*/tests/integration/**`, `apps/*/tests/contract/**`, `services/*/tests/integration/**`, `services/*/tests/contract/**`, `docs/evidencias/**` | — |
| Desarrolladores (`frontend-*`, `node-backend`, `auth-python`, `biometria`, `java-academico`, `php-biblioteca`) | Su carpeta, como hoy | `<carpeta>/tests/integration/**`, `<carpeta>/tests/contract/**` |
| `arquitecto` | Como hoy, incluido `contracts/**` (también `contracts/pact/**`) | `openspec/config.yaml` (ver abajo) |
| `infra` | Como hoy, más `scripts/verificar_repo.sh` y `scripts/diagnostico.sh` | `.github/workflows/separacion-roles.yml`, `.github/rulesets/**`, `.github/CODEOWNERS`, `scripts/ci_separacion_roles.py` (lo cubriría su glob `scripts/ci_*`) |
| `humano` (áreas `repo` y `claude`) | `.claude/**`, `.gga`, `openspec/config.yaml`, `.github/workflows/separacion-roles.yml`, `.github/rulesets/**`, `.github/CODEOWNERS`, `scripts/ci_separacion_roles.py`, `scripts/tests/**`, `scripts/aplicar_rulesets.sh`, `scripts/configurar_github.sh`, `scripts/crear_environment.sh` | — |
| `coordinador`, `documentador`, `revisor-seguridad` | Como hoy | — |

`infra/tests/` sigue siendo de `infra`: son verificaciones ejecutables de su propia zona (`PLT-*`), no pruebas de integración del producto.

### Rutas sin dueño hoy, ya asignadas

`git ls-files` en `15d93ec`: todo archivo versionado cae en **al menos** una zona de escritura. Los solapes que ya existen se mantienen, porque no tocan el mecanismo de control: `openspec/changes/**` (`coordinador`, `arquitecto`), `docs/adr/**` y `docs/arquitectura/**` (`arquitecto`, `coordinador`, `documentador`), `apps/*/README.md` y `services/*/README.md` (desarrollador, `documentador`), y `apps/*/Dockerfile` y `services/*/Dockerfile` (desarrollador, `infra`). El mecanismo de control (`zonas.json`, script, workflow, rulesets, `CODEOWNERS`, `.gga`) solo pertenece a `humano`.

| Ruta | Dueño | Motivo |
|---|---|---|
| `scripts/ci_separacion_roles.py`, `.github/workflows/separacion-roles.yml`, `scripts/tests/**` | `humano` | Hacen cumplir las zonas; ningún rol debe poder debilitarlos (§4) |
| `scripts/aplicar_rulesets.sh`, `scripts/configurar_github.sh`, `scripts/crear_environment.sh`, `.github/rulesets/**`, `.github/CODEOWNERS` | `humano` | Gobierno del repositorio y credenciales de GitHub; resuelve la pregunta de #29 para `configurar_github.sh` |
| `scripts/verificar_repo.sh`, `scripts/diagnostico.sh` | `infra` | Verifican el borde y el entorno; resuelve la pregunta de #29 para `verificar_repo.sh` |
| `scripts/trazabilidad.py` | `arquitecto` | Implementa la trazabilidad de `openspec/config.yaml` |
| `scripts/generar_aceptacion.py` | `tester` | Genera las pruebas pendientes de aceptación |
| `.gga` | `humano` | Es la puerta de revisión de cada commit |
| `openspec/config.yaml` | `humano` | Está dentro de `openspec/**`, pero `.claude/settings.json:106` (`Edit(openspec/config.yaml)` en `deny`) lo deniega a todos los agentes, también al `arquitecto`. En `zonas.json` sale de la zona del `arquitecto` y pasa a la de `humano`, para que la zona y el permiso digan lo mismo |
| `CLAUDE.md`, `README.md`, `Makefile`, `.editorconfig`, `.gitattributes`, `.gitignore` | `coordinador`, `documentador`, `infra` (como hoy) | — |

El archivo nuevo que no encaje en ninguna zona hace fallar `separacion-roles` (ROL-003), así que la tabla no puede quedarse desfasada sin que se note.

**Pactos.** `contracts/**`, también `contracts/pact/**`, sigue en la zona del `arquitecto` (inamovible 13: los contratos solo los cambia el `arquitecto`, con ADR). Hay una tensión que debe resolver el ADR de la tarea 1: `make test-contract` del `bff` genera `contracts/pact/bff-*.json`, y esas pruebas son ahora del tester. Mientras el ADR no diga otra cosa, el tester no versiona pactos generados. Si un pacto debe cambiar, el tester abre un issue y lo cambia el `arquitecto`. Los desarrolladores y el tester pueden **leer** todo `contracts/`, pactos incluidos, porque es la frontera contra la que implementan y prueban.

### Pruebas existentes: no se mueven

Hoy `services/*/tests/integration/` y `services/*/tests/contract/` solo contienen `.gitkeep` (`git ls-files`), y `apps/*` solo tiene `tests/unit/`. No hay ninguna prueba que migrar: basta con reasignar la zona.

Las rutas **no cambian** (no se mueven a `tests/integration/` en la raíz), por tres motivos:

1. El contrato de cada unidad (`make test-integration`, `make test-contract`) y la etapa `test` de su `Dockerfile` ejecutan las pruebas dentro de la imagen de la unidad, con su contexto de construcción. Sacarlas de la carpeta rompería ese contrato.
2. `ci.yml` decide qué unidades probar por ruta: una PR `test/` que toca `services/bff/tests/integration/` dispara la unidad `bff` sin cambios en el workflow.
3. `test_globs` de `openspec/config.yaml` ya cubre `services/**/test*/**`.

### Arnés de pruebas (lo aporta el desarrollador)

Las pruebas de integración de una unidad necesitan arrancar la aplicación (fábrica de la app, base de datos de prueba, Testcontainers). Un tester que no lee código no puede adivinarlo. Por eso:

- Cada desarrollador mantiene `<carpeta>/tests/support/` (fábricas, fixtures, arranque) y las dependencias de prueba en el manifiesto de su unidad (`package.json`, `pyproject.toml`, `pom.xml`, `composer.json`).
- `tests/support/` y el `README.md` de la unidad son legibles para el tester. El tester solo prueba por la frontera pública (HTTP, GraphQL, el contrato del shell); no importa clases internas.
- Si al tester le falta algo del arnés o una dependencia, abre un issue para el desarrollador; no edita el manifiesto.

En los backends, el arnés entra con el scaffold de la fase 6B.

## 2. Zonas de lectura (hook `lectura.py`)

| Rol | No lee |
|---|---|
| Desarrolladores (también `infra`, con la excepción de abajo) | `tests/**` (raíz), `*/tests/integration/**`, `*/tests/contract/**` |
| `tester` | Todo **excepto**: su zona de escritura, `contracts/**`, `openspec/**`, `docs/**`, cualquier `CLAUDE.md` y `README.md`, `apps/*/tests/support/**`, `services/*/tests/support/**`, `Makefile` (raíz y de unidad) |
| `arquitecto`, `coordinador`, `documentador`, `revisor-seguridad` | Sin restricción |

El desarrollador sí lee `<carpeta>/tests/unit/**` y `tests/support/**`.

**Excepción de `infra`:** mantiene el CI y las imágenes `test`, así que lee la configuración de las pruebas, aunque no las pruebas: `tests/package.json`, `tests/package-lock.json`, `tests/**/playwright.config.*` y `tests/**/tsconfig*.json`. Esas rutas exactas también quedan fuera de la detección literal en Bash, para que `cat tests/package.json` o `npx playwright test --config tests/acceptance/playwright.config.ts` no se bloqueen.

### Qué cubre el hook

`PreToolUse` con matcher `Read|Grep|Glob|Bash`:

Todas las rutas se normalizan con `os.path.realpath` antes de comparar, en `lectura.py` y en `ownership.py`. Si no, un enlace simbólico creado por Bash (`ln -s ../tests/integration services/bff/src/t`) daría acceso por Read a `services/bff/src/t/…`.

- **Read:** se bloquea por `file_path` resuelto. Cobertura completa para la herramienta.
- **Grep:** se bloquea si `path` está prohibido **o** es un ancestro de una ruta prohibida (p. ej. la raíz o `services/bff/`), sin excepción por `glob`, porque el `glob` de Grep filtra lo que se incluye, no lo que se excluye. El desarrollador busca en `services/bff/src`, no en `services/bff`. Se acepta esa fricción.
- **Glob:** solo devuelve nombres, no contenido. Se bloquea si `path` está prohibido; los nombres de archivos de prueba que aparezcan desde un ancestro se aceptan.
- **Bash del desarrollador:** cobertura **parcial (de mejor esfuerzo)**. Se bloquea el comando cuyo texto contiene literalmente una ruta prohibida (`tests/integration`, `tests/contract`, `tests/acceptance`) junto a un lector conocido (`cat`, `less`, `head`, `tail`, `grep`, `rg`, `sed`, `awk`, `git show`, `python`). **No** detecta `grep -r x services/bff`, rutas construidas en variables, `ln -s`, `git show <rev>:<ruta>` con la ruta escrita de otro modo, ni lo que no lleva ruta: `git diff origin/develop`, `git log -p`, `gh pr diff` o `gh api`.
- **Bash del tester:** **sin cobertura**. El tester tiene una lista de lo permitido («todo excepto»), y una lista de lo permitido no se puede comprobar con una búsqueda literal en el comando. `cat services/bff/src/sesion.ts` no se detecta. Queda declarado como limitación.

### Limitación conocida (Bash)

Igual que `ownership.py` con las escrituras, el hook de lectura no puede garantizar nada sobre Bash: analizar un comando de shell no es fiable (variables, sustitución de comandos, intérpretes). A diferencia de las escrituras, **las lecturas no dejan rastro** que CI pueda comprobar. La separación de lectura es, por tanto, una barrera contra el error y la tentación, no un control de seguridad frente a un agente adversario.

Alternativa más fuerte, fuera de alcance: `git sparse-checkout` por worktree, sin las rutas del tester en los worktrees de desarrollo. Cubre `cat` y `grep -r`, pero no el almacén de objetos (`git show origin/develop:<ruta>`), y obliga a que `make ci` en local omita integración y contrato. Se anota como trabajo futuro y se cita como limitación en la memoria de la tesis.

## 3. Fuente única: `.claude/zonas.json`

Hoy `ZONAS` está escrita a mano en `ownership.py`. Con tres consumidores (`ownership.py`, `lectura.py`, el check de CI), una copia por consumidor acabaría divergiendo. Se crea un único archivo de datos:

```json
{
  "roles": {
    "node-backend": {
      "escribe": ["services/bff/**", "services/admin-svc/**"],
      "excluye": ["services/*/tests/integration/**", "services/*/tests/contract/**"],
      "no_lee": ["tests/**", "*/*/tests/integration/**", "*/*/tests/contract/**"]
    },
    "tester": {
      "escribe": ["tests/**", "apps/*/tests/integration/**", "…"],
      "solo_lee": ["…"]
    }
  },
  "areas": { "bff": "node-backend", "admin-svc": "node-backend", "infra": "infra", "…": "…" }
}
```

Cada rol puede escribir además su `.claude/rules/aprendizajes/<rol>.md`. Una ruta pertenece a la zona si coincide con `escribe` y no con `excluye`.

**Semántica de los patrones.** `*` coincide con un solo segmento (no cruza `/`) y `**` con cero o más segmentos. **No** se usa `fnmatch`, cuyo `*` sí cruza `/`: con `fnmatch`, `apps/*/tests/integration/**` acepta `apps/shell/src/x/tests/integration/a.ts`, lo que dejaría al tester escribir dentro de `src/`. Los tres consumidores comparten un único comparador (`.claude/hooks/zonas.py`, importado por los hooks; el script de CI lo carga de la base) con pruebas propias (ROL-015).

## 4. Check `separacion-roles`

Va en un workflow propio, `.github/workflows/separacion-roles.yml`, no en `pr-convenciones.yml`, y entra en los checks obligatorios del ruleset de `develop`.

### El check no lo puede debilitar el PR que evalúa

Con `on: pull_request`, GitHub ejecuta el workflow **del PR**: un PR podría editar el workflow o el script para que el check pase siempre. Hacer checkout de la base dentro de ese workflow no basta, porque el PR puede borrar ese mismo paso. Por eso:

1. **Disparador `pull_request_target`.** GitHub toma el workflow de la rama base (`develop` o `main`), no del PR.
2. **Checkout de la base** (`ref: ${{ github.event.pull_request.base.sha }}`, `persist-credentials: false`). De ahí salen `scripts/ci_separacion_roles.py` y `.claude/zonas.json`.
3. **El head se usa solo para el diff**: `git fetch origin refs/pull/<n>/head` y `git diff -z --raw -M <base>...<head>`. `--raw` da los modos: se rechazan los enlaces simbólicos (`120000`) y los submódulos (`160000`) salvo para `humano`, y un cambio de tipo (`T`) cuenta como modificación. Ningún archivo del head se ejecuta, se importa ni se lee como configuración. La única excepción es la de §4 («Workflows que imitan el check»), y ahí se lee como texto.
4. **Falla cerrado.** Si falta `zonas.json` en la base, el JSON no es válido, la rama no se puede analizar o el diff falla, el script sale con código distinto de 0. La rama le llega entrecomillada y después de `--`.
5. **PR desde forks:** el check falla si `head.repo.full_name` no es `github.repository`. Todos los PR legítimos salen del propio repositorio.
6. **Permisos mínimos:** `contents: read`, `pull-requests: read`, sin secretos. `pull_request_target` es peligroso solo si ejecuta código del head con el token, y aquí no se ejecuta.
7. **El script, el workflow y sus pruebas son del `humano`** (§1), fuera de la zona de `infra`. Un PR de `infra` que los toque falla por zona, y lo evalúa la versión de la base (ROL-012).

Consecuencia buscada: un PR que cambia `zonas.json` o el script se evalúa con las reglas anteriores. Las reglas nuevas rigen desde el PR siguiente.

### Workflows que imitan el check

El ruleset exige el check por nombre de contexto. Un PR de `infra` podría añadir, dentro de `.github/workflows/`, un workflow con `on: pull_request` y un job llamado `separacion-roles` que siempre pase. Por eso el script lee como **texto** (sin ejecutarlo) cada `.github/workflows/*` que el diff añade, renombra o modifica, y falla si alguno define un job o un `name:` igual a `separacion-roles` (ROL-014). Es de mejor esfuerzo, igual que la detección literal en Bash: no ve un nombre construido con expresiones.

**Límite residual:** `ci.yml` (y su `ci-ok`) sigue con `pull_request` y en la zona de `infra`. Un PR de `infra` podría debilitar las pruebas de las unidades, o sacar el job `gobierno` de las `needs` de `ci-ok`, en ese mismo PR. Queda fuera de este cambio y se cubre con la revisión (§4, «Límite del check»).

**Merge queue:** `pull_request_target` no se ejecuta en `merge_group`. Si algún día se activa la cola de merge, el check se quedaría esperando y habría que rediseñarlo. Hoy no está activada.

### Rol a partir de la rama

Rama `<tipo>/<área>/<issue>-<slug>` (o `hotfix/<área>/…`):

1. Si `tipo` es `test`, el rol es `tester`, y `área` debe estar en la lista o ser `aceptacion`.
2. Si no, el rol es `areas[área]`. Un área que no está en la lista hace fallar el check.
3. El check falla si algún archivo del diff (`base...head`, incluidos borrados y renombres) no pertenece a la zona del rol. El mensaje lista cada archivo y la zona esperada.

Con esto, «un PR `feat/` no toca las pruebas del tester» y «un PR `test/` no toca código» no son reglas aparte: salen solas de la exclusión de zonas. Además detecta el caso de #28 (una rama `chore/infra/…` que toca `scripts/verificar_repo.sh`), cualquiera que haya sido la vía de escritura, Bash incluido.

### Lista cerrada de áreas

| Área | Rol |
|---|---|
| `shell`, `mf-sso`, `mf-admin`, `mf-academico`, `packages` | `frontend-react` |
| `mf-biblioteca` | `frontend-angular` |
| `bff`, `admin-svc` | `node-backend` |
| `auth-svc` | `auth-python` |
| `bio-svc` | `biometria` |
| `academico-svc` | `java-academico` |
| `biblioteca-svc` | `php-biblioteca` |
| `infra` | `infra` |
| `arquitectura` | `arquitecto` |
| `coordinacion` | `coordinador` |
| `docs` | `documentador` |
| `repo`, `claude` | `humano` (zona de §1; `repo` ya se usa, p. ej. `chore/repo/6-scaffold-frontends-2`, PR #20) |
| `aceptacion` | `tester` (solo con tipo `test`) |

Un PR toca un solo rol. Si una tarea necesita dos, son dos issues y dos PR.

### Exenciones

Una exención no evalúa nada, así que no puede depender solo del nombre de la rama: cualquier agente podría llamar a su rama `dependabot/x`. Se exime únicamente cuando el autor o el origen también lo confirman:

| Caso | Condición completa |
|---|---|
| Dependabot | `pull_request.user.login == 'dependabot[bot]'` y la rama empieza por `dependabot/` |
| Backmerge | autor `github-actions[bot]` y `head.ref` con la forma `chore/release/<n>-backmerge` |
| `develop → main` | `head.ref == 'develop'`, `base.ref == 'main'` y `head.repo.full_name == github.repository` |

Una rama `dependabot/…` o `chore/release/…` que no cumpla la condición completa se evalúa como cualquier otra y falla por área desconocida (ROL-007).

### Por qué no el trailer `Rol:`

- El área de la rama ya identifica el rol, porque cada issue es de un solo rol. Además, `separacion-roles` la valida en CI contra la lista cerrada, mientras que un trailer depende de que el agente lo escriba bien.
- Con el squash a `develop`, lo que se fusiona es el PR: el rol de cada commit no añade información.
- Un trailer solo aportaría si un PR mezclara roles, y eso queda prohibido.

### Límite del check

Todos los agentes empujan con la misma cuenta de GitHub, así que CI no distingue quién eligió el nombre de la rama: un agente podría nombrar su rama con otra área. El check detecta errores y escrituras fuera de zona por despiste. Frente a un agente que elige mal el área a propósito, el control es la revisión del PR: issue con su rol, `revisor-seguridad`, y que el humano fusiona a mano (el ruleset de `develop` exige 0 aprobaciones, `.github/rulesets/develop.json`). Las áreas `repo` y `claude` son las más sensibles: su zona incluye el propio mecanismo de control, y las usa solo el humano.

**Hueco declarado: la fusión.** «El humano fusiona a mano» no lo impone nada hoy: el ruleset no tiene `bypass_actors` ni exige aprobaciones, y todos usan la misma cuenta. Un agente que use el área `repo` o `claude` y fusione él mismo se salta todo el mecanismo. Este cambio lo reduce sin cerrarlo:

- `guard.py` bloquea, de mejor esfuerzo, `gh pr merge`, `gh api` contra `…/merge` y `git push` de ramas `*/repo/*` y `*/claude/*` desde cualquier sesión de agente (tarea 4).
- Para cerrarlo hace falta una señal que los agentes no compartan. Por ejemplo, que en las áreas `repo` y `claude` el check exija commits firmados con una clave del humano, verificada por la API de GitHub. Eso exige configurar la firma y queda como **decisión abierta** (tarea 12).

### Pruebas del check y de los hooks en CI

Se prueban con `unittest` (biblioteca estándar, sin dependencias). Un job nuevo, `gobierno`, en `ci.yml` ejecuta `python3 -m unittest discover -s scripts/tests` y `python3 -m unittest discover -s .claude/hooks/tests`. Corre siempre, porque es barato, y entra en las `needs` de `ci-ok`. Usa `pull_request`, no `pull_request_target`, a propósito: tiene que probar el código **del PR**.

## 5. Agente tester: renombrar, no duplicar

Se **renombra** `qa-aceptacion` a `tester`:

- El modelo pide un tester **único**. Dos agentes con zonas solapadas en `tests/**` duplicarían instrucciones y aprendizajes.
- El nombre `qa-aceptacion` deja de describir el rol (ahora también integración y contrato).
- Coste del cambio: el agente, su archivo de aprendizajes, `ZONAS`, la etiqueta `rol:qa-aceptacion`, la opción del campo del Project, la plantilla de issue, el `CLAUDE.md` raíz, `tests/acceptance/CLAUDE.md`, `openspec/README.md` y la tarea 1 de `graphql-sin-supergrafo`. Todo está en la lista de tareas; las referencias históricas (issues y PR cerrados) no se tocan.

## 6. Flujo por funcionalidad

1. **Especificar** (`arquitecto`): cambio SDD con escenarios.
2. **Pruebas pendientes** (`tester`, PR `test/aceptacion/…` o `test/<área>/…`): `test.fixme` para aceptación, integración y contrato, con el ID del escenario.
3. **Implementar** (desarrollador, PR `feat/<área>/…`): TDD con unitarias. No toca ni lee las pruebas del tester. Su PR no puede quitar ningún `.fixme`, porque las pruebas pendientes no están en su zona.
4. **Activar** (`tester`, PR `test/<área>/…`): tras el merge de 3, quita los `.fixme`, completa las pruebas y las deja en verde.
5. **Si una prueba del tester falla**, el tester abre un issue `fix` para el desarrollador con el ID del escenario, la entrada y lo observado frente a lo esperado, **sin pegar el código de la prueba**. El desarrollador lo reproduce con una unitaria.

Esto sustituye a la regla 7 actual de los agentes desarrolladores («quita su `.fixme` en `tests/acceptance/`…») y al paso 3 de `openspec/README.md` («escribe pruebas unitarias o de integración»).

## 7. Riesgos

- **Más PR por funcionalidad** (ida y vuelta 2→3→4). Se acepta a cambio de separar quién implementa de quién verifica.
- **Ventana sin cobertura** entre 3 y 4: el escenario figura como pendiente en la trazabilidad. En `develop` es informativo; el PR a `main` con `--estricto` lo bloquea hasta el paso 4.
- **Fricción del hook de lectura** (Grep acotado a `src/`). Se acepta.
