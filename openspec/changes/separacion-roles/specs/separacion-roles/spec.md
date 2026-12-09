# separacion-roles — Delta del cambio `separacion-roles`

Capacidad nueva, prefijo `ROL`. Fuente: `design.md` de este cambio. Las pruebas (`unittest`) del check de CI van en `scripts/tests/`; las de los hooks, en `.claude/hooks/tests/`. Las ejecuta el job `gobierno` de `ci.yml`.

## ADDED Requirements

### Requisito: Cada PR cabe en la zona del rol que deduce su rama
El check `separacion-roles` DEBE deducir el rol de la rama del PR (`tester` si el tipo es `test`; si no, el rol del área según la lista cerrada de `.claude/zonas.json`) y DEBE fallar si algún archivo del diff, incluidos borrados y renombres, queda fuera de la zona de ese rol. El workflow, el script y `.claude/zonas.json` DEBEN tomarse de la rama base; del head solo se toma la lista de archivos del diff.

#### Scenario: [ROL-001] PR de desarrollo que toca una prueba del tester falla
- **Nivel**: servicio
- **GIVEN** un PR desde `feat/bff/40-sesion` a `develop`
- **WHEN** su diff incluye `services/bff/src/sesion.ts` y `services/bff/tests/integration/sesion.spec.ts`
- **THEN** `separacion-roles` falla
- **AND** el mensaje nombra `services/bff/tests/integration/sesion.spec.ts` y el rol `node-backend`

#### Scenario: [ROL-002] PR de pruebas que toca código falla
- **Nivel**: servicio
- **GIVEN** un PR desde `test/bff/41-sesion-integracion` a `develop`
- **WHEN** su diff incluye `services/bff/tests/integration/sesion.spec.ts` y `services/bff/src/sesion.ts`
- **THEN** `separacion-roles` falla
- **AND** el mensaje nombra `services/bff/src/sesion.ts` y el rol `tester`

#### Scenario: [ROL-003] Archivo fuera de la zona del área falla aunque no sea una prueba
- **Nivel**: servicio
- **GIVEN** un PR desde `chore/infra/42-borde` a `develop`
- **WHEN** su diff incluye `infra/edge/Caddyfile` y `scripts/verificar_repo.sh`
- **THEN** `separacion-roles` falla
- **AND** el mensaje nombra `scripts/verificar_repo.sh`

#### Scenario: [ROL-004] Área que no está en la lista cerrada falla
- **Nivel**: servicio
- **GIVEN** un PR desde `feat/backend/43-algo` a `develop`
- **WHEN** se ejecuta `separacion-roles`
- **THEN** falla con un mensaje que cita el área `backend` como desconocida
- **AND** no evalúa ningún archivo del diff

#### Scenario: [ROL-005] PR dentro de su zona pasa
- **Nivel**: servicio
- **GIVEN** un PR desde `feat/bff/44-csrf` a `develop`
- **WHEN** su diff incluye solo `services/bff/src/csrf.ts`, `services/bff/tests/unit/csrf.spec.ts` y `.claude/rules/aprendizajes/node-backend.md`
- **THEN** `separacion-roles` pasa

#### Scenario: [ROL-006] PR de pruebas de aceptación dentro de la zona del tester pasa
- **Nivel**: servicio
- **GIVEN** un PR desde `test/aceptacion/45-login` a `develop`
- **WHEN** su diff incluye solo `tests/acceptance/login.spec.ts` y `services/bff/tests/contract/auth-svc.spec.ts`
- **THEN** `separacion-roles` pasa

#### Scenario: [ROL-007] Solo se eximen las ramas cuyo autor y origen lo confirman
- **Nivel**: servicio
- **GIVEN** un PR desde `dependabot/npm_and_yarn/apps/shell/vite-6.0.1` abierto por `dependabot[bot]`, otro desde `chore/release/50-backmerge` abierto por `github-actions[bot]` y otro desde `develop` a `main` del mismo repositorio
- **WHEN** se ejecuta `separacion-roles` en cada uno
- **THEN** los tres pasan sin evaluar el diff
- **AND** un PR desde `dependabot/x` abierto por `kechavez2` que toca `.claude/zonas.json` falla por área desconocida, nombrando `dependabot`

#### Scenario: [ROL-012] El PR no puede debilitar el check que lo evalúa
- **Nivel**: servicio
- **GIVEN** un PR desde `chore/infra/46-ci` a `develop` que cambia `scripts/ci_separacion_roles.py` para que siempre termine con código 0, cambia `.github/workflows/separacion-roles.yml` y añade `scripts/**` a la zona de `infra` en `.claude/zonas.json`
- **WHEN** se ejecuta `separacion-roles`
- **THEN** se ejecutan el workflow, el script y `zonas.json` de la base (`develop`), no los del PR
- **AND** el check falla nombrando los tres archivos, fuera de la zona de `infra`
- **AND** ningún archivo del head se ejecuta ni se lee como configuración

#### Scenario: [ROL-014] Enlaces simbólicos, submódulos y workflows que imitan el check fallan
- **Nivel**: servicio
- **GIVEN** un PR desde `chore/infra/47-ci` a `develop`
- **WHEN** su diff añade `infra/t` como enlace simbólico (modo `120000`), o un submódulo (modo `160000`), o `.github/workflows/x.yml` con un job llamado `separacion-roles`
- **THEN** `separacion-roles` falla en cada uno de los tres casos, nombrando el archivo y el motivo
- **AND** `x.yml` se lee como texto y no se ejecuta

#### Scenario: [ROL-015] El comodín `*` de las zonas no cruza carpetas
- **Nivel**: servicio
- **GIVEN** la zona del `tester` con `apps/*/tests/integration/**`
- **WHEN** el comparador compartido evalúa `apps/shell/tests/integration/a.ts` y `apps/shell/src/x/tests/integration/a.ts`
- **THEN** la primera ruta pertenece a la zona y la segunda no
- **AND** `ownership.py`, `lectura.py` y `scripts/ci_separacion_roles.py` dan el mismo resultado para las dos rutas

#### Scenario: [ROL-016] El check falla cerrado
- **Nivel**: servicio
- **GIVEN** una base sin `.claude/zonas.json`, o con un `zonas.json` que no es JSON válido, o un PR desde un fork
- **WHEN** se ejecuta `separacion-roles`
- **THEN** el check sale con código distinto de 0 y un mensaje que dice cuál de los tres casos es

### Requisito: Los hooks locales aplican las zonas de escritura y lectura de cada rol
`ownership.py` DEBE leer las zonas de `.claude/zonas.json` y respetar sus exclusiones; `lectura.py` DEBE bloquear Read, Grep y Glob sobre las rutas que el rol no lee, y DEBE bloquear de mejor esfuerzo los comandos Bash que nombran literalmente una ruta prohibida.

#### Scenario: [ROL-008] El desarrollador no escribe pruebas de integración de su propia carpeta
- **Nivel**: servicio
- **GIVEN** una sesión con el agente `node-backend`
- **WHEN** intenta Write sobre `services/bff/tests/integration/sesion.spec.ts`
- **THEN** `ownership.py` sale con código 2
- **AND** el mensaje indica que esa ruta es de la zona de `tester`

#### Scenario: [ROL-009] El desarrollador no lee las pruebas del tester
- **Nivel**: servicio
- **GIVEN** una sesión con el agente `node-backend`
- **WHEN** intenta Read sobre `tests/acceptance/login.spec.ts`, Grep con `path` igual a `services/bff` sin `glob` que excluya `tests/integration` y `tests/contract`, o Bash `cat services/bff/tests/contract/pacto.spec.ts`
- **THEN** `lectura.py` bloquea las tres llamadas con código 2
- **AND** permite Read sobre `services/bff/tests/unit/csrf.spec.ts` y Grep con `path` igual a `services/bff/src`
- **AND** bloquea Read sobre `services/bff/src/t/sesion.spec.ts` cuando `services/bff/src/t` es un enlace simbólico a `services/bff/tests/integration`

#### Scenario: [ROL-010] El tester no lee código fuera de su zona y de los contratos
- **Nivel**: servicio
- **GIVEN** una sesión con el agente `tester`
- **WHEN** intenta Read sobre `services/bff/src/sesion.ts`
- **THEN** `lectura.py` bloquea con código 2
- **AND** permite Read sobre `contracts/token-interno/contrato.md`, `services/bff/tests/support/app.ts`, `services/bff/README.md` y `services/bff/Makefile`

#### Scenario: [ROL-011] Roles sin restricción de lectura no se bloquean
- **Nivel**: servicio
- **GIVEN** una sesión con el agente `revisor-seguridad` o `arquitecto`
- **WHEN** intenta Read sobre `services/bff/src/sesion.ts` y sobre `tests/acceptance/login.spec.ts`
- **THEN** `lectura.py` permite ambas lecturas

#### Scenario: [ROL-013] Infra lee la configuración de las pruebas, no las pruebas
- **Nivel**: servicio
- **GIVEN** una sesión con el agente `infra`
- **WHEN** intenta Read sobre `tests/package.json` y `tests/acceptance/playwright.config.ts`, y Bash `npx playwright test --config tests/acceptance/playwright.config.ts`
- **THEN** `lectura.py` permite las tres llamadas
- **AND** bloquea con código 2 Read sobre `tests/acceptance/login.spec.ts` y Bash `cat tests/acceptance/login.spec.ts`
