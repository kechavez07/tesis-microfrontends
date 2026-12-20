# metricas — Especificación (delta: capacidad nueva)

## Propósito
Reconstruir las sesiones de esfuerzo de speckit-metricas 0.3.0 a partir de los metadatos de los registros de Claude Code, sin modificar la extensión ni copiar contenido de mensajes. Fuente: `openspec/changes/metricas-desde-claude/design.md` y ADR-0025.

Convenciones de las pruebas: `fixture` es un árbol sintético con la forma de `~/.claude/projects` creado en un directorio temporal. `U` es `minutos_inactividad_pausa` de `config.json` (30 en los fixtures). Las horas se expresan con 2 decimales y la zona de los fixtures es `UTC`.

## ADDED Requirements

### Requisito: Salida compatible con la extensión
El adaptador DEBE escribir un CSV por sesión en `metricas/sesiones/`, con las columnas de `$script:LogColumns` en el mismo orden.

#### Scenario: [MET-001] Una fila por sesión y worktree con el esquema de la extensión
- **Nivel**: aceptacion
- **GIVEN** un fixture con dos carpetas de proyecto (`wt-a`, `wt-b`), tres sesiones principales (dos en `wt-a`, una en `wt-b`) y un subagente en una de ellas
- **WHEN** se ejecuta `metricas_desde_claude.py --tarifas <t> --origen <fixture> --datos <tmp> --escribir`
- **THEN** el código de salida es 0 y `<tmp>/sesiones/` contiene exactamente 3 archivos `claude-<sessionId>-<worktree>.csv`
- **AND** cada uno tiene una fila de datos y un encabezado igual, columna por columna, a `$script:LogColumns` de `lib-metricas.ps1`
- **AND** el subagente no genera una fila propia

#### Scenario: [MET-002] Re-ejecutar no duplica
- **Nivel**: aceptacion
- **GIVEN** la ejecución de MET-001 ya hecha
- **WHEN** se ejecuta de nuevo el mismo comando
- **THEN** `<tmp>/sesiones/` tiene los mismos 3 archivos con los mismos bytes (SHA-256 igual)
- **AND** ninguna `clave=` aparece en más de una fila

#### Scenario: [MET-003] Ningún contenido de mensajes llega a las salidas
- **Nivel**: aceptacion
- **GIVEN** un fixture con `CENTINELA-NO-COPIAR` en `message.content`, `lastPrompt`, `toolUseResult` y `attachment`, y con `cwd=/home/persona/x/wt-a`
- **WHEN** se ejecuta con `--escribir`
- **THEN** ni los CSV de sesión, ni el resumen de simultaneidad, ni `stdout`, ni `stderr` contienen `CENTINELA-NO-COPIAR` ni `/home/persona`

#### Scenario: [MET-004] El origen queda intacto
- **Nivel**: aceptacion
- **GIVEN** el SHA-256, el `mtime` y la lista de archivos de todo el fixture
- **WHEN** se ejecuta con `--escribir`
- **THEN** los tres son iguales después de la ejecución

### Requisito: Interfaz y modo seguro
El adaptador DEBE exigir el archivo de tarifas y DEBE ejecutarse en ensayo salvo que se pida escribir.

#### Scenario: [MET-005] Sin tarifas no se ejecuta
- **Nivel**: servicio
- **WHEN** se ejecuta sin `--tarifas`, o con un `--tarifas` que no es JSON válido
- **THEN** el código de salida es 2, `stderr` nombra el parámetro y no se crea ningún archivo

#### Scenario: [MET-006] Ensayo por defecto
- **Nivel**: servicio
- **GIVEN** el fixture de MET-001
- **WHEN** se ejecuta sin `--escribir`
- **THEN** el código de salida es 0, `stdout` informa `sesiones=3` y `<tmp>/sesiones/` y `<tmp>/salidas/` no tienen archivos nuevos

### Requisito: Tiempos de sesión
El adaptador DEBE calcular el inicio, el fin y las horas activas sin los huecos mayores que `U`, y `horas_agente` por turnos de la persona.

#### Scenario: [MET-007] Huecos mayores que el umbral son pausa automática
- **Nivel**: servicio
- **GIVEN** una sesión con eventos a las 10:00, 10:20, 11:00 (hueco de 40 min) y 11:10
- **WHEN** se calcula la sesión
- **THEN** `fecha=` la del primer evento, `inicio=10:00`, `fin=11:10`, `minutos_pausa_auto=40` y `notas.activo_h=0.50`

#### Scenario: [MET-008] Un hueco igual al umbral no corta
- **Nivel**: servicio
- **GIVEN** una sesión con eventos a las 10:00 y 10:30
- **WHEN** se calcula la sesión
- **THEN** `minutos_pausa_auto=0` y `notas.activo_h=0.50`

#### Scenario: [MET-009] horas_agente por turnos
- **Nivel**: servicio
- **GIVEN** una sesión con un prompt de persona a las 10:00, respuestas y `tool_result` hasta las 10:15, un prompt de persona a las 10:40, eventos hasta las 10:50, un hueco de 45 min y un último evento del mismo turno a las 11:35
- **WHEN** se calcula la sesión
- **THEN** `horas_agente=0.42` (15 + 10 min). El `tool_result` no abre turno y el hueco de 45 min no cuenta

#### Scenario: [MET-010] horas_humano se reparte entre sesiones solapadas
- **Nivel**: servicio
- **GIVEN** dos sesiones del mismo desarrollador activas de 10:00 a 11:00, y una tercera activa de 11:00 a 11:30, con `reparto_humano=prorrateo`
- **WHEN** se calculan las sesiones
- **THEN** las dos primeras tienen `horas_humano=0.50` y la tercera, `0.50`
- **AND** la suma de `horas_humano` (1.50) es igual a `horas_humano_union` del resumen del día
- **AND** con `reparto_humano=bruto`, las tres tienen `1.00`, `1.00` y `0.50`

### Requisito: Consumo de tokens y costo
El adaptador DEBE contar cada respuesta una sola vez, incluir los subagentes y calcular el costo solo con las tarifas dadas.

#### Scenario: [MET-011] Tokens deduplicados con subagentes
- **Nivel**: servicio
- **GIVEN** una sesión cuya respuesta `msg_1` aparece en 3 líneas con `usage` {input 10, output 20, cache_creation 30, cache_read 40}, y un subagente con la respuesta `msg_2` {1, 2, 3, 4} repetida en 2 líneas
- **WHEN** se calcula la sesión
- **THEN** `tokens=110` y `notas` tiene `tok_in=11;tok_out=22;tok_cc=33;tok_cr=44`

#### Scenario: [MET-012] Costo por tarifa y vacío sin tarifa
- **Nivel**: servicio
- **GIVEN** las tarifas `{"modelo-x": {"entrada": 1, "salida": 2, "cache_escritura": 3, "cache_lectura": 4}}` en USD por millón de tokens, y una sesión de `modelo-x` con 1 000 000 de tokens de cada tipo
- **WHEN** se calcula la sesión
- **THEN** `costo_usd=10.00`
- **AND** si la sesión también usa `modelo-y`, que no está en las tarifas, `costo_usd` queda vacío y `stderr` contiene `AVISO tarifa-ausente modelo-y`

### Requisito: Modelo, rol y fase
El adaptador DEBE tomar el modelo y el razonamiento del registro, y la fase, del rol con un mapa configurable que solo use fases de la extensión.

#### Scenario: [MET-013] Modelo y nivel predominantes
- **Nivel**: servicio
- **GIVEN** una sesión con 900 `output_tokens` de `claude-opus-x`, 100 de `claude-sonnet-x` y una respuesta `<synthetic>`, y con `perTurnEffort` `high` en 3 respuestas y `medium` en 1
- **WHEN** se calcula la sesión
- **THEN** `modelo_ia=claude-opus-x`, `nivel_razonamiento=high`, `notas.modelos_extra=claude-sonnet-x` y `<synthetic>` no aparece

#### Scenario: [MET-014] Fase desde el rol
- **Nivel**: servicio
- **GIVEN** sesiones con `agentSetting` `arquitecto`, `qa-aceptacion`, `infra`, `documentador`, `coordinador`, `revisor-seguridad` y `biometria`, una sin `agentSetting` en la rama `feat/bff/12-x` y otra sin `agentSetting` en `chore/zzz/7-x`
- **WHEN** se calculan con los mapas por defecto
- **THEN** las fases son `especificar`, `probar`, `infraestructura`, `gestion`, `gestion`, `analizar`, `implementar`, `implementar` (rol `node-backend` por el área) y `gestion` (rol `sin-rol`, con aviso)
- **AND** con `metricas/claude-adaptador.json` = `{"fase_por_rol": {"infra": "integrar"}}`, la sesión de `infra` da `integrar` y las demás no cambian

#### Scenario: [MET-027] Solo fases de la extensión
- **Nivel**: servicio
- **GIVEN** un `claude-adaptador.json` con `{"fase_por_rol": {"revisor-seguridad": "verificar"}}`
- **WHEN** se ejecuta el adaptador
- **THEN** el código de salida es 2, `stderr` nombra la fase `verificar` y no se escribe ningún archivo
- **AND** con los mapas por defecto, toda `fase` emitida está en `$script:Phases`, leído de `lib-metricas.ps1`

### Requisito: Funcionalidad desde la rama
El adaptador DEBE derivar `funcionalidad` de la rama con las reglas de `design.md` §4.2 y anotar la regla aplicada. Ninguna rama cae en `000-proyecto` sin anotarlo.

#### Scenario: [MET-015] Rama con issue
- **Nivel**: servicio
- **WHEN** la rama es `feat/auth/67-bio-svc-sin-modelos` o `test/qa/140-migraciones`
- **THEN** `funcionalidad` es `067-bio-svc-sin-modelos` o `140-migraciones`, y `notas.origen_funcionalidad=rama-issue`

#### Scenario: [MET-016] Rama hotfix
- **Nivel**: servicio
- **WHEN** la rama es `hotfix/bff/9-cookie`
- **THEN** `funcionalidad=009-cookie`, `notas.origen_funcionalidad=rama-issue` y `retrabajo=si`
- **AND** para `feat/bff/9-cookie`, `retrabajo=no`

#### Scenario: [MET-017] Rama sin issue
- **Nivel**: servicio
- **GIVEN** un repositorio temporal con la rama `spec/arquitecto/metricas-desde-claude`
- **WHEN** un commit de `<base>..<rama>` contiene `Refs #250`
- **THEN** `funcionalidad=250-metricas-desde-claude` y `notas.origen_funcionalidad=refs-commit`
- **AND** si ningún commit contiene `Refs #N`, `funcionalidad=sin-issue-metricas-desde-claude`, `origen_funcionalidad=sin-issue` y `stderr` contiene `AVISO rama-sin-issue`

#### Scenario: [MET-018] Ramas de integración y rama vacía
- **Nivel**: servicio
- **WHEN** la rama es `develop` o `main`
- **THEN** `funcionalidad=000-proyecto` y `notas.origen_funcionalidad=rama-integracion`
- **AND** si `gitBranch` falta, está vacío o es `HEAD`, `funcionalidad=sin-rama` y `stderr` contiene `AVISO rama-desconocida`

#### Scenario: [MET-019] Sesión que cambia de rama
- **Nivel**: servicio
- **GIVEN** una sesión con 40 min de turnos en `feat/bff/12-x` y 10 min en `develop`
- **WHEN** se calcula la sesión
- **THEN** `funcionalidad=012-x` y `notas.ramas_extra=develop`

### Requisito: Agentes simultáneos
El adaptador DEBE escribir un resumen por día y total con el máximo y el promedio de sesiones con turnos solapados.

#### Scenario: [MET-020] Resumen de simultaneidad
- **Nivel**: aceptacion
- **GIVEN** un fixture con tres sesiones principales el mismo día, con turnos A 10:00–11:00, B 10:30–11:30 y C 10:45–11:00, y un subagente de A activo de 10:50 a 10:55
- **WHEN** se ejecuta con `--escribir`
- **THEN** `<tmp>/salidas/agentes-simultaneos-claude.csv` tiene la fila del día con `sesiones=3`, `max_simultaneas=3`, `horas_reloj_con_agentes=1.50`, `horas_agente_sumadas=2.25`, `promedio_simultaneas=1.50` y `max_con_subagentes=4`
- **AND** una fila `fecha=total` con los mismos valores

### Requisito: Commits y líneas de código
El adaptador DEBE calcular los commits y las LOC de cada sesión desde Git con las mismas reglas de clasificación que la extensión.

#### Scenario: [MET-021] LOC con las reglas de config.json
- **Nivel**: servicio
- **GIVEN** un repositorio temporal con la rama `feat/bff/12-x` y dos commits dentro de `[inicio, fin]` de la sesión: uno añade 10 líneas en `services/bff/src/a.ts`, 5 en `services/bff/src/a.spec.ts`, 7 en `docs/x.md` y 3 en `package-lock.json`; el otro elimina 4 líneas de `a.ts` con el trailer `Causa: defecto`. Además hay un commit de la rama fuera del intervalo
- **WHEN** se calcula la sesión con el `config.json` del repositorio
- **THEN** `commits=2`, `loc_agregadas=10`, `loc_pruebas_agregadas=5`, `loc_eliminadas=4`, `loc_elim_defecto=4`, `loc_elim_sin_clasificar=0`, y `commit_inicio` y `commit_fin` son los SHA cortos de esos dos commits

#### Scenario: [MET-022] Rama borrada con PR
- **Nivel**: servicio
- **GIVEN** un repositorio temporal sin la rama `feat/bff/12-x`, con un commit en `origin/develop` de asunto `feat(bff): x (#77)`, y dos sesiones de esa rama con `prNumber=77`
- **WHEN** se calculan las sesiones
- **THEN** la sesión con el `fin` más tardío recibe `commits=1` y las LOC de ese commit, y la otra recibe `commits=0` y `notas.loc=squash-en-otra-sesion`
- **AND** una sesión sin rama ni `prNumber` deja `commits` y `loc_*` vacíos y `stderr` contiene `AVISO sin-commits`

### Requisito: Idempotencia frente al hook y a las sesiones manuales
El adaptador NO DEBE sobrescribir las sesiones medidas por el hook ni duplicar las sesiones manuales.

#### Scenario: [MET-023] La sesión del hook gana
- **Nivel**: servicio
- **GIVEN** `<tmp>/sesiones/hook-1.csv` con `notas` `clave=claude:S1@wt-a;origen=hook`, y un fixture con la sesión `S1` en `wt-a` y la sesión `S2`
- **WHEN** se ejecuta con `--escribir`
- **THEN** `hook-1.csv` no cambia, no se crea `claude-S1-wt-a.csv`, se crea `claude-S2-wt-a.csv` y `stderr` contiene `AVISO clave-existente`
- **AND** si `claude-S2-wt-a.csv` ya existía con `origen=adaptador` y otra tarifa, se sobrescribe con el nuevo `costo_usd`

#### Scenario: [MET-024] La sesión manual solapada gana
- **Nivel**: servicio
- **GIVEN** una fila manual sin `clave=`, con `herramienta=claude-code`, `funcionalidad=067-x`, `fecha=2026-12-09`, `inicio=01:15` y `fin=01:54`, y una sesión reconstruida de `067-x` activa entre 01:30 y 02:10 de ese día
- **WHEN** se ejecuta con `--escribir`
- **THEN** la sesión reconstruida no se escribe y `stderr` contiene `AVISO solapa-manual`
- **AND** una sesión de `067-x` activa de 03:00 a 03:30 sí se escribe

### Requisito: Tolerancia a errores
Los datos corruptos o ilegibles NO DEBEN abortar la ejecución.

#### Scenario: [MET-025] Líneas corruptas
- **Nivel**: servicio
- **GIVEN** una sesión cuya línea 3 está truncada y cuya línea 5 no es JSON
- **WHEN** se ejecuta
- **THEN** el código de salida es 0, la sesión se calcula con las demás líneas y `stderr` contiene `AVISO linea-corrupta <archivo>:3` y `:5`, sin el texto de esas líneas

#### Scenario: [MET-026] Archivo ilegible o carpeta vacía
- **Nivel**: servicio
- **GIVEN** un `*.jsonl` sin permiso de lectura, una carpeta de proyecto sin `*.jsonl` y una sesión sin carpeta `subagents/`
- **WHEN** se ejecuta
- **THEN** el código de salida es 0, `stderr` contiene `AVISO archivo-ilegible` para el primero y las demás sesiones del fixture se escriben
