# Tareas: métricas desde los registros de Claude Code

Las tareas de `infra` siguen TDD (`strict_tdd: true`): primero la prueba que falla, y cada prueba cita su ID en el nombre o en un comentario. Todos los fixtures son sintéticos. Ningún registro real de `~/.claude/projects` entra al repositorio (R8, R11).

| # | Tarea | Área | Rol | Escenarios | Depende de |
|---|---|---|---|---|---|
| 1 | Habilitar la zona y la trazabilidad: en `.claude/hooks/ownership.py`, `tools/metricas/**` para `infra` y `metricas/**` para `coordinador`; en `scripts/trazabilidad.py`, `"tools"` en `TEST_DIRS`; en `openspec/config.yaml`, la capacidad `metricas: MET` y el glob `tools/**/test_*.py`; en `CLAUDE.md`, la fila `tools/metricas` del mapa. Los agentes tienen vetados `.claude/hooks/**` y `openspec/config.yaml`, así que la persona hace o aprueba esos cambios | `.claude/`, `scripts/`, `openspec/config.yaml`, `CLAUDE.md` | `coordinador` (con la persona) | — | — |
| 2 | Crear `metricas/tarifas-modelos.json` con `moneda`, `fuente` (URL oficial), `fecha` y, por modelo usado en los registros, `entrada`, `salida`, `cache_escritura` y `cache_lectura` en USD por millón de tokens. La persona da los precios: no se inventan | `metricas/` | `coordinador` (con la persona) | MET-012 | 1 |
| 3 | Pruebas de aceptación pendientes en `tests/metricas/test_aceptacion_metricas.py` (pytest, `pytest.mark.skip` hasta la tarea 8) y el generador de fixtures sintéticos `tests/metricas/fixtures.py`, con el contenido centinela `CENTINELA-NO-COPIAR` | `tests/metricas` | `qa-aceptacion` | MET-001, MET-002, MET-003, MET-004, MET-020 | 1 |
| 4 | Esqueleto de `tools/metricas/` (`Makefile` con `lint` y `test-unit`), CLI con `--tarifas` obligatorio, ensayo por defecto, carga de `config.json` y de `claude-adaptador.json`, validación de fases contra `lib-metricas.ps1`, lector JSONL con la lista cerrada de campos y avisos | `tools/metricas` | `infra` | MET-005, MET-006, MET-025, MET-026, MET-027 | 1 |
| 5 | Tiempos: tramos activos, `minutos_pausa_auto`, turnos y `horas_agente`, prorrateo de `horas_humano` | `tools/metricas` | `infra` | MET-007, MET-008, MET-009, MET-010 | 4 |
| 6 | Tokens deduplicados con subagentes, costo por tarifas, modelo y razonamiento predominantes, rol y fase | `tools/metricas` | `infra` | MET-011, MET-012, MET-013, MET-014 | 4 |
| 7 | Funcionalidad por rama, `retrabajo` por tipo, LOC y commits con las reglas de `Get-FileKind`/`Get-LocSummary`, y la regla del squash por PR | `tools/metricas` | `infra` | MET-015, MET-016, MET-017, MET-018, MET-019, MET-021, MET-022 | 5 |
| 8 | Escritura idempotente (`claude-<sessionId>-<worktree>.csv`), prioridad del hook y de las filas manuales, resumen de simultaneidad. Quitar el `skip` de las pruebas de la tarea 3 | `tools/metricas`, `tests/metricas` | `infra` | MET-001, MET-002, MET-003, MET-004, MET-020, MET-023, MET-024 | 3, 6, 7 |
| 9 | Ejecutar el adaptador sobre los registros reales, primero en ensayo y luego con `--escribir`; comparar `prorrateo` y `bruto` con las ~20 h estimadas; correr `recolectar.ps1`; abrir el PR `chore(metricas)` con los CSV de sesión (sin el resumen, que está en `.gitignore`) | `metricas/` | `coordinador` | — | 2, 8 |
| 10 | Documentar el método de medición y sus limitaciones (`design.md` §9) en `docs/evidencias/metricas-esfuerzo.md`, con la tabla de simultaneidad de la tarea 9 | `docs/evidencias` | `documentador` | — | 9 |
| 11 | Al archivar: copiar `specs/metricas/spec.md` a `openspec/specs/metricas/spec.md`, pasar ADR-0025 a «aceptado» y actualizar el recuento de escenarios en `CLAUDE.md` (lo hace el coordinador) | `openspec/`, `docs/adr` | `arquitecto` | Todos | 8 |

Notas:

- Las tareas 5 y 6 son independientes entre sí y pueden ir en paralelo.
- El hook `.claude/hooks/metricas_sesion.py` no forma parte de este cambio. Si se implementa, debe cumplir la clave de `design.md` §5, y MET-023 fija el lado del adaptador.
- El CI no ejecuta `tools/metricas` mientras la persona no añada su `make test-unit` a `ci.yml` (rol `infra`, opcional y fuera de este cambio).
