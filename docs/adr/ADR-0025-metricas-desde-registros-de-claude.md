# ADR-0025: Métricas de esfuerzo reconstruidas desde los registros de Claude Code

- **Estado:** propuesto
- **Fecha:** 2026-12-20
- **Decisiones afectadas:** ninguna de D1–D12. Es una decisión de método de medición de la tesis.
- **Diagramas afectados:** ninguno.

## Contexto

speckit-metricas 0.3.0 registra el esfuerzo con sesiones manuales o con hooks `before_*` de Spec Kit. El proyecto usa OpenSpec y trabaja con varios agentes en paralelo, cada uno en su worktree. `sesion.ps1` admite una sola sesión activa y `horas_agente` se llena a mano. Por eso la última toma de datos dio unas 1 h y 0 agentes frente a unas 20 h reales. Los registros locales de Claude Code guardan los metadatos necesarios (tiempo, modelo, tokens, esfuerzo, rol, rama y PR) de cada sesión y de cada subagente.

## Decisión

Las sesiones pasadas se reconstruyen con un adaptador de solo lectura, `tools/metricas/metricas_desde_claude.py` (dueño: `infra`). El adaptador escribe CSV con el esquema de la extensión, sin modificarla, y sigue las reglas de `openspec/changes/metricas-desde-claude/design.md`:

1. Clave de idempotencia `claude:<sessionId>@<worktree>`, compartida con el futuro hook. La fila del hook y la manual prevalecen sobre la reconstruida.
2. `horas_humano` se reparte en el tiempo entre las sesiones solapadas, de modo que su suma es la unión del tiempo activo. `horas_agente` se suma por sesión.
3. La fase sale del rol (`revisor-seguridad` → `analizar`) y la funcionalidad, de la rama, con reglas explícitas para las ramas sin issue y las de integración.
4. El costo solo se calcula con un archivo de tarifas versionado que se pasa como parámetro obligatorio.
5. Solo se leen metadatos: ningún contenido de mensajes llega a los archivos derivados.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Registrar a mano las sesiones pasadas | No es reproducible, no hay datos de tokens ni de modelo, y ya falló (2 sesiones en 11 días) |
| Modificar `sesion.ps1` para varias sesiones activas | Modifica el núcleo de la extensión y no recupera el pasado |
| `horas_humano` bruto por sesión | Con N agentes en paralelo, multiplica por N el esfuerzo de una sola persona y sesga COCOMO y el costo humano. Se conserva en `notas.activo_h` y como opción `bruto` |
| Usar `totalCostUSD` del registro | No está en todos los registros y no es una tarifa trazable. Se puede usar como verificación, no como fuente |
| Mapear `revisor-seguridad` a `verificar` | `verificar` no está entre las fases de la extensión, y `recolectar.ps1` descartaría esas horas de `h_humano_total` |
| Usar `000-proyecto` para toda rama sin issue | Esconde trabajo de funcionalidades en el trabajo transversal. Se reserva para `develop` y `main`, anotado |

## Consecuencias

- Hay una capacidad nueva `metricas` (prefijo `MET`), una carpeta `tools/metricas/` y una zona nueva en `ownership.py` para `infra`. `metricas/**` pasa a la zona del `coordinador`.
- Los resultados de esfuerzo de la tesis dependen del umbral `minutos_inactividad_pausa` y del prorrateo. Ambos se documentan como limitaciones del método.
- El formato JSONL de Claude Code no es un contrato público: si cambia, el adaptador avisa y las pruebas con fixtures detectan la diferencia.
- `sessionId` aparece en `metricas/sesiones/` versionado (riesgo R-6 del diseño).
