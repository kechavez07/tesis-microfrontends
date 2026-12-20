# Diseño: adaptador `metricas_desde_claude`

## 0. Piezas afectadas

| Pieza                                                                                        | Cambio                                                                                                                                             | Dueño                                                                            |
| -------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------- |
| `tools/metricas/` (nueva)                                                                    | CLI `metricas_desde_claude.py`, módulos internos, `Makefile` (`lint`, `test-unit`), pruebas `tests/test_*.py` con fixtures sintéticos              | `infra`                                                                          |
| `tests/metricas/` (nueva)                                                                    | Pruebas de aceptación de `MET-001` a `MET-004` y `MET-020` (pytest sobre el CLI)                                                                   | `qa-aceptacion`                                                                  |
| `metricas/tarifas-modelos.json` (nuevo)                                                      | Tarifas por modelo, con fuente y fecha                                                                                                             | persona, vía `coordinador`                                                       |
| `metricas/claude-adaptador.json` (nuevo, opcional)                                           | Sustituye los valores por defecto (mapas de fase y rol, reparto, carpetas)                                                                         | `coordinador`                                                                    |
| `metricas/sesiones/claude-*.csv`                                                             | Datos generados y versionados por PR `chore(metricas)`                                                                                             | `coordinador`                                                                    |
| `.claude/hooks/ownership.py`, `scripts/trazabilidad.py`, `openspec/config.yaml`, `CLAUDE.md` | Zona de `tools/metricas/**` para `infra` y de `metricas/**` para `coordinador`; `tools` en `TEST_DIRS`; capacidad `metricas: MET`; fila en el mapa | persona (los agentes tienen vetados `.claude/hooks/**` y `openspec/config.yaml`) |
| `.specify/extensions/metricas/**`, `metricas/config.json`                                    | **Sin cambios**                                                                                                                                    | —                                                                                |

**Diagramas 1–10:** ninguno cambia, porque el adaptador no forma parte del sistema desplegado. **D1–D12:** ninguna cambia.

**Por qué `tools/` y no `scripts/` (D-M1).** En `scripts/` están los guiones del repositorio que el CI ejecuta (`trazabilidad.py`, `ci_*`), con dueño por archivo. El adaptador, en cambio, es una herramienta local con sus propios módulos, pruebas y `Makefile`, lee el `$HOME` de la persona y nunca corre en CI con datos reales. Una carpeta propia aísla esa superficie y deja la zona del hook en una sola regla (`tools/metricas/**`).

**Por qué `infra`.** Es el rol que ya escribe Python de herramientas (`scripts/ci_compose.py`) y es dueño del `Makefile` y de `.github/`. Las otras opciones no encajan: `coordinador` no implementa con TDD, `documentador` solo escribe documentación y un rol nuevo sería desproporcionado para una herramienta.

**Nivel de los escenarios.** `scripts/trazabilidad.py` solo reconoce los niveles `aceptacion` y `servicio`. En este cambio, `servicio` es el nivel de las pruebas unitarias de la herramienta (`tools/metricas/tests/test_*.py`). Un nivel `unidad` no lo reconocería, y el escenario pasaría a `servicio` sin aviso.

## 1. Interfaz de línea de comandos

```
python3 tools/metricas/metricas_desde_claude.py \
    --tarifas metricas/tarifas-modelos.json      # obligatorio
    [--origen ~/.claude/projects]                # raíz de los registros
    [--carpetas '-home-*-Tesis-tesis-*']         # glob de carpetas de proyecto; también en claude-adaptador.json
    [--repo .]                                   # repositorio Git para LOC y la rama base
    [--datos metricas]                           # carpeta con config.json y sesiones/ (respeta METRICAS_DIR)
    [--zona America/Guayaquil]                   # zona de inicio/fin/fecha; por defecto, la del sistema
    [--desarrollador kechavez2]                  # por defecto, git config user.name
    [--escribir]                                 # sin esta opción: ensayo, sin archivos
```

- **Códigos de salida.** `0` cuando termina, aunque haya avisos. `2` cuando los argumentos o la configuración no son válidos: falta `--tarifas`, el JSON no es válido o hay una fase desconocida (`MET-005`, `MET-027`).
- **Salida.** Los avisos van a `stderr` con el formato `AVISO <código> <archivo>[:<línea>] <motivo>`. Al final se escribe una línea de resumen en `stdout` (sesiones leídas, escritas, omitidas por clave y avisos). Ni los avisos ni el resumen incluyen contenido de mensajes.
- **Dependencias.** Solo la biblioteca estándar de Python 3.10 o posterior (`json`, `csv`, `zoneinfo`, `subprocess` para `git`). Las pruebas usan `pytest`.

## 2. Lectura y modelo de eventos

1. Se recorren las carpetas `--origen/<--carpetas>`. Cada `*.jsonl` del primer nivel es una sesión principal, y cada `<sessionId>/subagents/agent-*.jsonl` es un subagente de esa sesión. `model-calls/` y `*.meta.json` no se leen.
2. Cada línea se decodifica con `json.loads`. Si falla, la línea se omite y se emite `AVISO linea-corrupta` (`MET-025`). Un archivo ilegible se omite con `AVISO archivo-ilegible` (`MET-026`).
3. **Campos que se leen (lista cerrada):** `type`, `timestamp`, `sessionId`, `cwd`, `gitBranch`, `prNumber`, `isSidechain`, `isMeta`, `userType`, `promptSource`, `turnOrigin`, `version`, `effort`, `perTurnEffort`, `agentSetting`, `message.id`, `message.model`, `message.usage.{input_tokens, output_tokens, cache_creation_input_tokens, cache_read_input_tokens}` y, para clasificar los registros `user`, solo la clave `type` de cada bloque de `message.content`. **Nunca** se leen como texto `message.content`, `lastPrompt`, `toolUseResult`, `attachment` ni `hookAdditionalContext` (`MET-003`).
4. **Prompt de persona.** Un registro `type=user` con `isMeta` distinto de `true` y `isSidechain=false`, cuyo contenido es una cadena o tiene algún bloque cuyo `type` no es `tool_result`. Si existen, `promptSource`/`turnOrigin` (`typed`/`human`) lo confirman. Un `tool_result` no abre turno.
5. **Worktree.** Es el nombre base de `cwd` normalizado (minúsculas, `[a-z0-9-]`). Si `cwd` falta, se usa el nombre de la carpeta de proyecto. Las rutas absolutas no se escriben en ningún CSV.
6. **Tiempo.** Los `timestamp` ISO-8601 están en UTC y se convierten a `--zona`. `fecha` e `inicio` corresponden al primer evento, y `fin`, al último (`HH:MM`). Una sesión que cruza la medianoche se queda en una sola fila con la fecha de inicio.

## 3. Cálculos por sesión

| Columna | Regla |
|---|---|
| `proyecto` | `config.json.proyecto` |
| `desarrollador` | `--desarrollador` o `git config user.name` |
| `inicio`, `fin`, `fecha` | §2.6 |
| `minutos_pausa_auto` | Suma de los huecos entre eventos consecutivos de la sesión principal mayores que `U = minutos_inactividad_pausa` (`MET-007`). Un hueco igual a `U` no corta (`MET-008`) |
| `minutos_pausa` | `0` (no hay pausas manuales) |
| tramos activos | El intervalo `[primero, último]` cortado en cada hueco mayor que `U` |
| `horas_humano` | Con `reparto_humano=prorrateo` (por defecto): `∫ 1/k(t) dt` sobre los tramos activos de la sesión, donde `k(t)` es el número de sesiones principales del mismo desarrollador con un tramo activo en `t`. Así, la suma de todas las filas es igual a la unión del tiempo activo (`MET-010`). Con `bruto`, es la duración de los tramos. Redondeo a 2 decimales |
| `horas_agente` | Suma de los turnos. Un turno va de un prompt de persona hasta el último evento anterior al siguiente prompt (o al fin), sin los huecos mayores que `U` dentro del turno. Los subagentes no suman tiempo, porque corren dentro del turno (`MET-009`) |
| `tokens` | Suma de `input + output + cache_creation + cache_read` de cada `message.id` distinto (primera aparición) de la sesión y de sus subagentes. Los registros sin `message.id` o con modelo `<synthetic>` no cuentan (`MET-011`, D-M6) |
| `costo_usd` | `Σ_modelo Σ_tipo tokens/1e6 × tarifa[modelo][tipo]`. Si un modelo usado no está en `--tarifas`, `costo_usd` queda vacío (no 0) y se emite `AVISO tarifa-ausente <modelo>` (`MET-012`) |
| `modelo_ia` | El modelo con más `output_tokens` deduplicados de la sesión principal. Los demás van a `notas` (`MET-013`) |
| `nivel_razonamiento` | El valor de `perTurnEffort` o de `effort` más frecuente entre las respuestas de la sesión principal. Vacío si no hay ninguno |
| `herramienta`, `version_herramienta` | `claude-code` y el `version` más reciente del registro |
| `fase` | `fase_por_rol[rol]` (§4.1) |
| `funcionalidad` | §4.2 |
| `actividad` | `Sesion reconstruida de Claude Code: <rol> en <worktree>`, sin contenido de mensajes |
| `retrabajo` | `si` si el tipo de la rama está en `retrabajo_por_tipo` (por defecto `["fix", "hotfix"]`); si no, `no` |
| `commit_*`, `commits`, `loc_*` | §6 |
| `notas` | Pares `clave=valor` separados por `;`, en este orden: `clave`, `origen=adaptador`, `rol`, `rama`, `origen_funcionalidad`, `activo_h` (bruto), `tok_in`, `tok_out`, `tok_cc`, `tok_cr`, `modelos_extra`, `ramas_extra`, `subagentes` (número) |

## 4. Mapas configurables

`tools/metricas/` trae los valores por defecto. `metricas/claude-adaptador.json`, si existe, los sustituye clave a clave. Al arrancar se comprueba que toda fase de los mapas exista en `$script:Phases`, que se lee del texto de `.specify/extensions/metricas/scripts/powershell/lib-metricas.ps1`. Si alguna no existe, el adaptador termina con código 2 (`MET-027`).

### 4.1 Rol → fase

| Rol (`agentSetting`) | Fase |
|---|---|
| `arquitecto` | `especificar` |
| `qa-aceptacion` | `probar` |
| `infra` | `infraestructura` |
| `documentador`, `coordinador` | `gestion` |
| `revisor-seguridad` | `analizar` (D-M5: `verificar` no está entre las fases de la extensión) |
| `frontend-react`, `frontend-angular`, `node-backend`, `auth-python`, `biometria`, `java-academico`, `php-biblioteca` | `implementar` |
| rol desconocido | `implementar` y `AVISO rol-desconocido` |

Si falta `agentSetting`, el rol sale de `rol_por_area[<área de la rama>]` (`shell`/`mf-sso`/`mf-admin`/`mf-academico` → `frontend-react`, `mf-biblioteca`/`angular` → `frontend-angular`, `bff`/`admin-svc` → `node-backend`, `auth`/`auth-svc` → `auth-python`, `bio`/`bio-svc` → `biometria`, `academico` → `java-academico`, `biblioteca` → `php-biblioteca`, `infra`/`ci` → `infra`, `tests`/`qa` → `qa-aceptacion`, `arquitectura`/`arquitecto` → `arquitecto`, `docs` → `documentador`). En `develop` o `main` sin `agentSetting`, el rol es `coordinador`. En cualquier otro caso es `sin-rol`, con fase `gestion` y aviso (`MET-014`).

### 4.2 Rama → funcionalidad (D-M4)

Se evalúan en orden y gana la primera regla que encaje. `notas.origen_funcionalidad` registra cuál fue:

| # | Rama | `funcionalidad` | `origen_funcionalidad` | Justificación |
|---|---|---|---|---|
| 1 | `<tipo>/<área>/<N>-<slug>` o `hotfix/<área>/<N>-<slug>` | `NNN-<slug>` (`N` con ceros a la izquierda hasta 3 cifras) | `rama-issue` | Es la forma de las dos sesiones manuales (`067-bio-svc-sin-modelos`) y del `^\d{3}-` de `Get-CurrentFeature` (`MET-015`, `MET-016`) |
| 2 | `<tipo>/<área>/<slug>` sin número | `NNN-<slug>` si algún commit de la rama (`<base>..<rama>`) o el squash del PR trae `Refs #N` | `refs-commit` | Recupera el issue sin red (`MET-017`) |
| 3 | La misma, sin `Refs #N` | `sin-issue-<slug>` y `AVISO rama-sin-issue` | `sin-issue` | Visible y agrupable. No se esconde en el trabajo transversal |
| 4 | `develop` o `main` | `000-proyecto` | `rama-integracion` | En estas ramas trabaja el coordinador, en coordinación transversal, que es justo lo que `000-proyecto` significa en la extensión. Queda anotado, no implícito (`MET-018`) |
| 5 | Vacía, `HEAD` o cualquier otra | `sin-rama` y `AVISO rama-desconocida` | `sin-rama` | — |

Si la sesión cambia de rama, se usa la rama con más `horas_agente` y las demás van a `notas.ramas_extra` (`MET-019`). Los issues de 4 o más cifras se escriben sin relleno (riesgo R-4).

## 5. Idempotencia y relación con el hook (D-M2)

- **Clave.** `claude:<sessionId>@<worktree>`. `sessionId` es un UUID por sesión, y el worktree distingue una sesión reanudada desde otra carpeta.
- **Archivo.** `metricas/sesiones/claude-<sessionId>-<worktree>.csv`, con una fila. El nombre no depende de la fecha ni de los cálculos, así que re-ejecutar el adaptador sobrescribe el mismo archivo con el mismo contenido (`MET-002`). Las filas se ordenan y el CSV se escribe en UTF-8 sin BOM, con `\n` y punto decimal, como `Write-CsvFile`.
- **Antes de escribir**, se lee la columna `notas` de todos los `metricas/sesiones/*.csv` (`historico.csv` incluido) para buscar `clave=`:
  - Si la clave ya está con `origen=hook`, o en un archivo que no es el del adaptador, no se escribe y se emite `AVISO clave-existente` (`MET-023`). Gana el hook porque mide en tiempo real.
  - Si la clave solo está en el propio `claude-*.csv`, se recalcula y se sobrescribe. Así se pueden corregir tarifas o mapas.
- **Contrato del hook.** `.claude/hooks/metricas_sesion.py` DEBE escribir `notas` empezando por `clave=claude:<sessionId>@<worktree>;origen=hook` y normalizar el worktree igual que §2.5. Puede usar el mismo nombre de archivo, y en ese caso el adaptador detecta `origen=hook` dentro del archivo y no lo toca.
- **Sesiones manuales.** Si una fila sin `clave=` y con `herramienta=claude-code` tiene la misma `funcionalidad` y su intervalo `[inicio, fin]` se solapa con la sesión reconstruida, gana la manual: no se escribe la reconstruida y se emite `AVISO solapa-manual` (`MET-024`). Así se conservan los datos que puso la persona (`actividad`, `retrabajo`).

## 6. LOC y commits

Primero se busca la rama de la sesión en `refs/heads/<rama>` o en `refs/remotes/origin/<rama>`. La base es `merge-base(<rama>, origin/develop)`, o `origin/main` para `hotfix/`.

1. Si la rama existe, los commits son los de `git log --no-merges <base>..<rama>` cuya fecha de autor cae en `[inicio, fin]` de la sesión.
2. Si la rama no existe y la sesión tiene `prNumber`, se usa el commit de `origin/develop` (o `origin/main`) cuyo asunto termina en `(#<prNumber>)`. Se asigna solo a la última sesión (por `fin`) de esa rama. Las demás sesiones de la rama quedan con `commits=0`, `loc_*=0` y `notas.loc=squash-en-otra-sesion` (`MET-022`).
3. Si no hay ninguna de las dos cosas, `commit_*`, `commits` y `loc_*` quedan vacíos (no 0) y se emite `AVISO sin-commits`.

LOC repite `Get-FileKind` y `Get-LocSummary`: una ruta que empieza con un prefijo de `rutas_excluidas` o que encaja con `archivos_excluidos` no cuenta, solo cuentan las `extensiones_codigo`, y una ruta que encaja con `patron_pruebas` cuenta como prueba. El trailer `Causa: requisito|defecto|refactor` clasifica las líneas eliminadas de producción y el resto va a `loc_elim_sin_clasificar` (`MET-021`). Los binarios (`-` en `numstat`) no cuentan. Las expresiones regulares de `config.json` se compilan con `re` y la prueba fija su equivalencia con .NET en los patrones actuales.

## 7. Resumen de agentes simultáneos

`metricas/salidas/agentes-simultaneos-claude.csv`. La carpeta está en `.gitignore` y se regenera en cada ejecución. Sus columnas:

`fecha, sesiones, max_simultaneas, promedio_simultaneas, horas_reloj_con_agentes, horas_agente_sumadas, horas_humano_union, max_con_subagentes`

- Los intervalos de agente de cada sesión principal son sus turnos (§3, `horas_agente`), partidos a medianoche en `--zona`. `k(t)` es el número de sesiones con un turno activo en `t`.
- `max_simultaneas` es `max k`. `horas_reloj_con_agentes` es la medida de `{k ≥ 1}`. `horas_agente_sumadas` es `∫ k dt`. `promedio_simultaneas` es `horas_agente_sumadas / horas_reloj_con_agentes`, a 2 decimales.
- `horas_humano_union` es la medida de la unión de los tramos activos (§3). Debe ser igual a la suma de `horas_humano` del día con `prorrateo`.
- `max_con_subagentes` cuenta además cada subagente entre su primer y su último evento, cortado en huecos mayores que `U`.
- La última fila tiene `fecha=total`. Sus columnas de horas son la suma de los días, `max_*` es el máximo, `promedio_simultaneas` es el cociente de los totales y `sesiones` cuenta las sesiones distintas (`MET-020`).

`recolectar.ps1` no lee este archivo, porque leerlo sería modificar el núcleo. Sí lee los CSV de sesión, de modo que `h_humano_total`, `h_agente_total`, `tokens`, `costo_ia` y `modelos_ia` salen bien sin tocarlo.

## 8. Privacidad (R11 por analogía, R8)

- No se lee ningún texto de mensaje (§2.3). Los avisos citan el archivo y el número de línea, nunca el contenido.
- En las salidas no aparecen rutas absolutas, `cwd`, correos, `account*`, `organizationUuid` ni `requestId`. `sessionId` sí aparece en la clave: es un identificador local, no una credencial (riesgo R-6).
- Los fixtures de prueba son sintéticos y llevan contenido centinela (`CENTINELA-NO-COPIAR`) en `message.content`, `lastPrompt` y `toolUseResult`. Ningún registro real entra al repositorio (`MET-003`).
- El origen se abre en solo lectura (`open(..., "rb")`), sin crear, renombrar ni tocar archivos (`MET-004`).

## 9. Limitaciones documentadas

- **La espera del agente y el trabajo humano se estiman con los huecos entre eventos.** No hay ninguna señal de teclado. Si la persona lee o piensa durante más de `U` minutos sin escribir, ese tiempo pasa a `minutos_pausa_auto`. Si deja la sesión abierta con un agente trabajando, el tiempo cuenta como activo.
- `horas_agente` incluye el tiempo en que una herramienta espera permiso, porque el registro no lo separa de forma fiable.
- Con el prorrateo, `horas_humano` de cada fila no es la duración de esa sesión sino su parte del tiempo humano. La duración bruta está en `notas.activo_h`.
- Una sesión que se reanuda días después da una sola fila con una pausa automática larga.
- Si la rama se borró y el PR no aparece en el registro, no hay LOC.

## 10. Riesgos y mitigaciones

| # | Riesgo | Mitigación |
|---|---|---|
| R-1 | El formato JSONL de Claude Code no es un contrato público y puede cambiar | Lista cerrada de campos (§2.3), aviso por campo ausente, pruebas con fixtures por versión y `version_herramienta` en cada fila |
| R-2 | Doble conteo con el hook o con las sesiones manuales | Clave común (§5), prioridad de `origen=hook` y de las filas manuales (`MET-023`, `MET-024`) |
| R-3 | El prorrateo o `bruto` cambian mucho los resultados de la tesis | Decisión en ADR-0025, valor bruto en `notas`, opción configurable y comparación en la tarea 9 |
| R-4 | Issues ≥ 1000 rompen la forma `NNN-` | Hoy son < 300; se escriben sin relleno y la regla queda documentada |
| R-5 | Expresiones regulares .NET frente a `re` de Python | Prueba de equivalencia sobre los patrones actuales de `config.json` (`MET-021`) |
| R-6 | `sessionId` en el CSV versionado | Es un UUID local y no da acceso. Si la persona lo objeta, la clave pasa a `sha256(sessionId)[:16]` antes de la primera escritura real |
| R-7 | Tarifas desactualizadas | Archivo versionado con `fuente` y `fecha`. Recalcular es idempotente (§5) |
| R-8 | `trazabilidad.py` no ve las pruebas de `tools/` | La tarea 1 añade `tools` a `TEST_DIRS`. Hasta entonces, los escenarios viven en `openspec/changes/` |
| R-9 | Los registros de los subagentes duplican usage de la sesión principal | Se deduplica por `message.id` en toda la sesión (`MET-011`) |
