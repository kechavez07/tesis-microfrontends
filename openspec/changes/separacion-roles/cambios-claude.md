# Cambios que aplica el humano

- **Parte A** (`.claude/` y `openspec/config.yaml`): tarea 4 de `tasks.md`. Rama `chore/claude/<issue>-separacion-roles`, después del PR previo de hooks (#29, tarea 3) y del PR SDD con el ADR (tareas 1 y 2).
- **Parte B** (check de separación): tarea 6. Rama `ci/repo/<issue>-separacion-roles`, después del job `gobierno` (tarea 5).

Antes de abrir cada PR: `revisor-seguridad` sobre la rama.

# Parte A — `.claude/`

## Archivos nuevos

1. **`.claude/zonas.json`**: fuente única de zonas (§3 del diseño), con `roles.<rol>.escribe`, `excluye`, `no_lee` / `solo_lee` / `lee_ademas` (la excepción de `infra`) y el mapa `areas` (§4, incluidas `repo` y `claude` → `humano`). Las zonas siguen la tabla de dueños de §1: `scripts/verificar_repo.sh` y `scripts/diagnostico.sh` → `infra`; `scripts/trazabilidad.py` → `arquitecto`; `scripts/generar_aceptacion.py` → `tester`; `scripts/ci_separacion_roles.py`, `scripts/tests/**`, `.github/workflows/separacion-roles.yml`, `.github/rulesets/**`, `.github/CODEOWNERS`, el resto de `scripts/`, `.gga` y `.claude/**` → `humano`.
2. **`.claude/hooks/lectura.py`**: hook `PreToolUse` con argumento `<rol>`, según §2 del diseño: Read por `file_path`; Grep por `path` (bloquea también los ancestros de rutas prohibidas sin un `glob` que las excluya); Glob por `path`; Bash con detección literal de rutas prohibidas. Lee `.claude/zonas.json`. Sale con código 2 y un mensaje que dice qué ruta y por qué, y que pida lo que necesite por issue.
3. **`.claude/agents/tester.md`**: el contenido de `qa-aceptacion.md`, más:
   - alcance: integración, contrato, aceptación, carga y seguridad;
   - caja negra: solo prueba por la frontera pública y usa `tests/support/` de cada unidad;
   - flujo de §6 (pruebas pendientes → activar tras el merge del desarrollador → issue `fix` sin pegar código de prueba);
   - hooks `ownership.py tester` (Write/Edit) y `lectura.py tester` (Read/Grep/Glob/Bash).
4. **`.claude/rules/aprendizajes/tester.md`**: el contenido de `qa-aceptacion.md` con `paths` ampliados a `apps/*/tests/integration/**`, `apps/*/tests/contract/**`, `services/*/tests/integration/**` y `services/*/tests/contract/**` (sin `contracts/pact/**`, que sigue siendo del `arquitecto` mientras el ADR de la tarea 1 no decida otra cosa).
5. **`.claude/hooks/zonas.py`**: comparador compartido por `ownership.py`, `lectura.py` y el script de CI, en el que `*` es un solo segmento y `**` cero o más; nada de `fnmatch` (§3 del diseño). Lee y valida `zonas.json`, y si el archivo falta o no es válido lanza un error (fallo cerrado).
5b. **`.claude/hooks/tests/`**: pruebas `unittest` (sin pytest) de `zonas.py`, `ownership.py` y `lectura.py`, con los IDs `ROL-008` a `ROL-011`, `ROL-013` y `ROL-015` en el nombre (`test_rol_009_…`). Las ejecuta el job `gobierno` de `ci.yml` (tarea 5).

## Archivos que cambian

6. **`.claude/hooks/ownership.py`**: lee `ZONAS` de `.claude/zonas.json` mediante `zonas.py`, en vez de tenerlas escritas a mano; resuelve la ruta con `os.path.realpath`, no con `abspath` (igual que `lectura.py`); aplica `excluye`; en el mensaje de bloqueo nombra el rol dueño de la ruta (ROL-008). La clave `qa-aceptacion` pasa a `tester`.
7. **Agentes desarrolladores** (`frontend-react`, `frontend-angular`, `node-backend`, `auth-python`, `biometria`, `java-academico`, `php-biblioteca`, e `infra` solo para lectura, con su excepción de configuración de pruebas):
   - añadir el hook `lectura.py <rol>` con matcher `Read|Grep|Glob|Bash`;
   - **sustituir la regla 7** («quita su `.fixme` en `tests/acceptance/`…») por: «Solo escribes pruebas unitarias en `tests/unit/`. No escribes ni lees las de integración, contrato y aceptación: son del tester. Mantienes `tests/support/` y las dependencias de prueba de tu unidad. Si el tester te abre un issue `fix`, reprodúcelo con una unitaria»;
   - donde citen pruebas de integración o de contrato propias (p. ej. `GraphQlTester` y Testcontainers en `java-academico.md`), moverlo a «arnés que el tester usa».
8. **`.claude/agents/coordinador.md`**: el paso 2 pide a `tester` (no a `qa-aceptacion`) las pruebas pendientes y, tras cada merge de un desarrollador, el PR `test/` que las activa; el paso 3 exige que el área de la rama esté en `.claude/zonas.json`. **No** cambiar `model:` (tarea 11, decisión abierta).
8b. **`.claude/hooks/guard.py`**: bloqueo de mejor esfuerzo, en cualquier sesión de agente, de `gh pr merge`, `gh api` contra rutas `…/merge` y `git push` de ramas `*/repo/*` o `*/claude/*` (§4, «Hueco declarado: la fusión»). Tú los ejecutas fuera de las sesiones de agente.
9. **`.claude/settings.json`**: solo si hace falta registrar algo global; los hooks de rol van en el frontmatter de cada agente, como hoy.

## `openspec/config.yaml` (denegado a todos los agentes por `.claude/settings.json:106`)

9b. Registrar la capacidad `separacion-roles` con prefijo `ROL` en `capabilities`.
9c. Añadir a `traceability.test_globs` `scripts/tests/**/*.py` y `.claude/hooks/tests/**/*.py`, para que la trazabilidad vea las pruebas de los ROL-*.

## Archivos que se borran

10. `.claude/agents/qa-aceptacion.md` y `.claude/rules/aprendizajes/qa-aceptacion.md` (sustituidos por 3 y 4). Conservar en `tester.md` los aprendizajes que ya hubiera.

## Comprobación (parte A)

- `python3 -m unittest discover -s .claude/hooks/tests` en verde (ROL-008 … ROL-011, ROL-013, ROL-015).
- `grep -rn "qa-aceptacion" .claude/` sin resultados.
- Abrir `claude --agent node-backend` en un worktree de prueba e intentar Read de `tests/acceptance/`: bloqueado.

# Parte B — check `separacion-roles` (fuera de `.claude/`, también tuyo)

11. **`scripts/ci_separacion_roles.py`**: solo biblioteca estándar, y debe fallar cerrado ante cualquier error.
    - **Entrada:** recibe la rama (entrecomillada y después de `--`), la base, el head, el autor y el repositorio del head.
    - **Zonas:** lee `.claude/zonas.json` del checkout, que es la base, a través de `.claude/hooks/zonas.py`, también de la base.
    - **Diff:** lo obtiene con `git diff -z --raw -M <base>...<head>` y evalúa las dos rutas de cada renombre.
    - **Modos:** rechaza los modos `120000` y `160000` salvo para `humano`, y trata `T` como modificación.
    - **Workflows:** falla si un `.github/workflows/*` del diff define un job o un `name:` `separacion-roles`. Lo lee como texto con `git show <head>:<ruta>`, sin ejecutarlo.
    - **Exenciones:** solo por autor y origen (tabla de «Exenciones» en §4 del diseño).
    - **Forks:** falla si el head viene de un fork.
12. **`.github/workflows/separacion-roles.yml`**:
    - `on: pull_request_target` (`opened`, `edited`, `synchronize`, `reopened`; ramas `develop` y `main`);
    - `permissions: { contents: read, pull-requests: read }`, sin secretos;
    - `actions/checkout` con `ref: ${{ github.event.pull_request.base.sha }}`, `persist-credentials: false` y `fetch-depth: 0`;
    - `git fetch origin "refs/pull/$PR/head"` (solo objetos, sin checkout);
    - la rama, el autor (`pull_request.user.login`) y `head.repo.full_name` se pasan por `env:`, nunca interpolados en `run:`, para evitar la inyección por nombre de rama;
    - nada del head se ejecuta ni se instala.
13. **`scripts/tests/test_ci_separacion_roles.py`**: `unittest` con repositorios git temporales (`tempfile`), un caso por escenario `ROL-001` … `ROL-007`, `ROL-012`, `ROL-014` y `ROL-016`.

## Comprobación (parte B)

- `python3 -m unittest discover -s scripts/tests` en verde.
- `actionlint .github/workflows/separacion-roles.yml` sin avisos.
- Tras el merge, abrir un PR de prueba `chore/infra/…` que toque `scripts/ci_separacion_roles.py`: el check falla (ROL-012).
