# Propuesta: separación desarrollador/tester (modelo estricto)

- **Issue:** pendiente
- **ADR:** **sí requiere**, del `arquitecto` (tarea 1, en el mismo PR que este cambio). Cierra la decisión abierta de `estado-del-proyecto.md` sobre la separación desarrollador/tester, redefine las zonas de escritura y de lectura, y decide si `contracts/pact/**` cambia de dueño (inamovible 13: los contratos solo los cambia el `arquitecto`, con ADR). El trailer `Rol:` se descarta y no forma parte de ese ADR.
- **Depende de:** el PR previo de hooks (#29: `guard.py` y control de zonas en `Stop`), que aplica el humano.

## Problema

Hoy cada desarrollador escribe sus pruebas unitarias, de integración y de contrato, y lee todo el repositorio. La misma persona (agente) que implementa decide qué demuestra que la implementación es correcta, y puede leer las pruebas de aceptación antes de programar. Además, las zonas solo se vigilan en local con Edit/Write: en #28 se editó desde Bash un archivo fuera de zona (`scripts/verificar_repo.sh`) y nada en CI lo detectó.

## Modelo estricto (frente a hoy)

| Punto | Hoy | Modelo estricto |
|---|---|---|
| Orquestador | `coordinador` con Opus | Sonnet 5.5 — **decisión abierta, fuera de este cambio** (tarea separada) |
| Desarrolladores | Unitarias, integración y contrato de su carpeta | Solo unitarias |
| Tester | `qa-aceptacion`: aceptación, carga y seguridad (`tests/`) | Tester único de integración, contrato y aceptación |
| Lectura cruzada | Sin restricción | El desarrollador no lee las pruebas del tester; el tester no lee código (caja negra) |
| CI | Sin check de separación | `separacion-roles`: el diff de cada PR cabe en la zona del rol que deduce de la rama |

## Alcance

1. **Zonas.** Las pruebas de integración y contrato de cada unidad pasan a la zona del tester; los desarrolladores conservan `tests/unit/`.
2. **Agente tester.** `qa-aceptacion` se renombra a `tester` (no se crea un agente nuevo).
3. **Hook de lectura por rol** para Read/Grep/Glob, con cobertura parcial de Bash anotada como limitación conocida.
4. **Fuente única de zonas** (`.claude/zonas.json`) que leen `ownership.py`, el hook de lectura y el check de CI.
5. **Check `separacion-roles`** en un workflow propio con `pull_request_target`: toma el script y las zonas de la base y del head solo el diff, con una lista cerrada de áreas de rama y su rol. El script y el workflow son del humano, no de `infra`.
6. **Dueño explícito** para las rutas que hoy no tienen ninguno (`scripts/` fuera de `ci_*`, `.gga`, rulesets) y el área `repo`.
7. **Flujo** actualizado en `CLAUDE.md`, `openspec/README.md` y los agentes.

## Fuera de alcance

- Cambio de modelo del coordinador (Opus → Sonnet): tarea separada, sin aplicar.
- Trailer `Rol:` por commit y su ADR: lo sustituye la deducción del rol por la rama.
- Aislamiento fuerte de lectura (sparse-checkout por worktree, permisos de sistema de archivos): se anota como trabajo futuro.
- Scaffold de los backends (fase 6B): este cambio solo fija qué debe incluir para el tester (arnés de pruebas).

## Escenarios

**Nuevos** (delta en `specs/separacion-roles/spec.md`, capacidad nueva con prefijo `ROL`): `ROL-001` a `ROL-016`, todos de nivel `servicio`. Se prueban con `unittest` en `scripts/tests/` (check de CI) y en `.claude/hooks/tests/` (hooks), desde el job `gobierno` de `ci.yml`.

**Modificados:** ninguno. Ningún escenario de `openspec/specs/` cambia de sentido; solo cambia quién escribe sus pruebas.
