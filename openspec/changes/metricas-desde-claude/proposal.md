# Propuesta: métricas de esfuerzo reconstruidas desde los registros de Claude Code

- **Issue:** pendiente (título propuesto: `spec(metricas): adaptador que reconstruye las sesiones de speckit-metricas desde los registros de Claude Code`)
- **ADR:** `docs/adr/ADR-0025-metricas-desde-registros-de-claude.md` (propuesto)
- **Decisiones que toca:** ninguna de D1–D12 cambia. El adaptador es herramienta de medición de la tesis, fuera del sistema. Aplica el espíritu de R11 (ningún contenido sensible en archivos derivados) y no toca R1–R10 ni R12–R15.
- **Capacidad nueva:** `metricas` (prefijo `MET`), escenarios `MET-001` a `MET-027`.

## Problema

La última toma de datos con speckit-metricas 0.3.0 dio unas 1 h de esfuerzo y 0 agentes, aunque se trabajaron unas 20 h con varios agentes en paralelo. Las causas:

1. En `metricas/sesiones/` solo hay 2 sesiones manuales (9-dic).
2. Los hooks `before_*` de la extensión solo se disparan con `/speckit-*`, y el proyecto usa OpenSpec.
3. `sesion.ps1` admite una sola sesión activa, pero se trabaja con varios worktrees y agentes a la vez.
4. `horas_agente` es opcional y se llena a mano.

Los registros de Claude Code (`~/.claude/projects/<carpeta-por-worktree>/<sessionId>.jsonl` y `<sessionId>/subagents/agent-*.jsonl`) guardan la marca de tiempo, el modelo, el uso de tokens, el esfuerzo de razonamiento, el rol (`agentSetting`), la rama (`gitBranch`) y el PR (`prNumber`) de cada evento. Con estos datos se puede reconstruir el pasado sin pedir nada a la persona.

## Alcance

1. Un CLI en Python (solo biblioteca estándar), `tools/metricas/metricas_desde_claude.py`, que **solo lee** `~/.claude/projects` y escribe un CSV por sesión en `metricas/sesiones/`, con el esquema exacto de `lib-metricas.ps1` (31 columnas, mismo orden).
2. Una fila por par (`sessionId`, worktree). Las horas activas se calculan sin los huecos mayores que `minutos_inactividad_pausa`, y el hueco pasa a `minutos_pausa_auto`. `horas_humano` se reparte entre las sesiones que se solapan (D-M3).
3. `horas_agente` se calcula por turnos: desde un prompt de la persona hasta el último evento antes del siguiente prompt, sin los huecos mayores que el umbral.
4. Tokens deduplicados por `message.id`, subagentes incluidos. `costo_usd` usa la tarifa por modelo de un archivo versionado que se pasa con un parámetro obligatorio (`--tarifas`). No hay tarifas por defecto.
5. El modelo y el nivel de razonamiento se toman del registro, y el rol, de `agentSetting`. La fase se deriva del rol con un mapa configurable.
6. La funcionalidad sale de la rama `<tipo>/<área>/<issue>-<slug>`. Hay reglas explícitas para las ramas sin issue, `develop`, `main`, `hotfix/...` y la rama vacía.
7. Un resumen `metricas/salidas/agentes-simultaneos-claude.csv` con el máximo y el promedio de sesiones solapadas por día y en total.
8. LOC y commits por sesión desde Git, con las mismas reglas de `Get-FileKind`/`Get-LocSummary` (`rutas_excluidas`, `archivos_excluidos`, `extensiones_codigo`, `patron_pruebas`, trailer `Causa:`).
9. Idempotencia y deduplicación contra el hook `.claude/hooks/metricas_sesion.py` (propuesto), con una clave de sesión común.
10. Tolerancia a errores: las líneas o los archivos corruptos se omiten con aviso, y ningún fallo de datos aborta la ejecución.

## Fuera de alcance

- Modificar el núcleo de la extensión (`.specify/extensions/metricas/**`) o `metricas/config.json`.
- Implementar el hook `.claude/hooks/metricas_sesion.py`. Este cambio solo fija la clave y el formato de `notas` que el hook debe respetar (`design.md` §5). Además, `.claude/hooks/**` está vetado a los agentes.
- Leer, guardar o resumir el contenido de los mensajes, los prompts, `lastPrompt` o los resultados de herramientas.
- Consultar GitHub (`gh`) o la red. Todo sale de los registros locales y de Git.
- Integrar el resumen de simultaneidad en `recolectar.ps1`, porque sería modificar el núcleo. La tesis lo consume directamente.
- Ejecutar el adaptador en CI con los registros reales. En CI solo corren sus pruebas con datos sintéticos.

## Escenarios

**Nuevos** en la capacidad `metricas`:

| ID | Nivel | Qué fija |
|---|---|---|
| MET-001 | aceptacion | Una fila por sesión y worktree con el esquema exacto de la extensión |
| MET-002 | aceptacion | Re-ejecutar no duplica ni cambia los archivos |
| MET-003 | aceptacion | Ningún contenido de mensajes llega a las salidas |
| MET-004 | aceptacion | El origen `~/.claude/projects` queda intacto |
| MET-005 | servicio | Sin `--tarifas` termina con código 2 y no escribe nada |
| MET-006 | servicio | Sin `--escribir` solo informa (ensayo) |
| MET-007 | servicio | Inicio, fin y horas activas sin los huecos mayores que el umbral |
| MET-008 | servicio | Un hueco igual al umbral no corta |
| MET-009 | servicio | `horas_agente` por turnos de la persona |
| MET-010 | servicio | `horas_humano` se reparte entre las sesiones solapadas |
| MET-011 | servicio | Tokens deduplicados por `message.id`, subagentes incluidos |
| MET-012 | servicio | `costo_usd` por tarifa, vacío si el modelo no tiene tarifa |
| MET-013 | servicio | El modelo y el nivel de razonamiento predominantes salen del registro |
| MET-014 | servicio | El rol sale de `agentSetting` y la fase, del mapa configurable |
| MET-015 | servicio | Una rama con issue da `NNN-slug` |
| MET-016 | servicio | `hotfix/...` da `NNN-slug` y `retrabajo=si` |
| MET-017 | servicio | Una rama sin issue busca `Refs #N` y, si no lo encuentra, da `sin-issue-<slug>` |
| MET-018 | servicio | `develop`/`main` dan `000-proyecto` con origen anotado, y la rama vacía da `sin-rama` |
| MET-019 | servicio | Una sesión que cambia de rama usa la rama predominante |
| MET-020 | aceptacion | Resumen de agentes simultáneos por día y total |
| MET-021 | servicio | LOC y commits con las reglas de `config.json` |
| MET-022 | servicio | Si la rama se borró, se usa el commit squash del PR una sola vez |
| MET-023 | servicio | Una sesión escrita por el hook no se sobrescribe |
| MET-024 | servicio | Una sesión manual solapada de la misma funcionalidad gana |
| MET-025 | servicio | Las líneas corruptas se omiten con aviso |
| MET-026 | servicio | Un archivo ilegible o una carpeta sin sesiones no bloquean |
| MET-027 | servicio | Toda fase emitida o configurada existe en la extensión |

Ningún escenario existente cambia. Ningún ID se reutiliza.

## Decisiones propias del cambio (detalle en `design.md` y ADR-0025)

- **D-M1.** La herramienta vive en `tools/metricas/` y su dueño es `infra`.
- **D-M2.** La clave de idempotencia es `claude:<sessionId>@<worktree>`.
- **D-M3.** `horas_humano` se reparte en el tiempo entre las sesiones solapadas (`reparto_humano: prorrateo`).
- **D-M4.** Convención de funcionalidad por rama (`design.md` §4).
- **D-M5.** `revisor-seguridad` se mapea a `analizar`, no a `verificar`, porque `verificar` no está en las fases de la extensión y `recolectar.ps1` descartaría esas horas.
- **D-M6.** `tokens` es la suma de los cuatro tipos de uso. El desglose va en `notas`.
