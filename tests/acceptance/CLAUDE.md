# tests/acceptance — pruebas de aceptación (ATDD)

**Stack:** Playwright + TypeScript contra el sistema completo (`docker compose up`), entrando por el `edge-proxy`.
**Subagente dueño:** `qa-aceptacion`.

## Reglas
- Una prueba por escenario de Nivel `aceptacion` de `openspec/specs/**/spec.md`, con el ID en el título: `test('[AUT-001] …')`.
- Las pruebas nuevas se generan con `python3 scripts/generar_aceptacion.py` y nacen como `test.fixme`.
- Al empezar una tarea, el trabajador quita `.fixme` de los escenarios de su tarea: la prueba debe fallar (RED) antes de implementar.
- Prueba comportamiento observable (HTTP, cookies, DOM, red), no detalles internos.
- Datos sintéticos. Para el flujo facial usa fotogramas generados o un servicio de prueba de `bio-svc` habilitado solo en el entorno de test; nunca rostros reales en el repo.
- No cambies el texto de un escenario desde aquí: si la especificación está mal, se corrige en `openspec/` con su PR.

## Comandos
```bash
npm ci && npx playwright install --with-deps chromium
BASE_URL=https://localhost npx playwright test
python3 ../../scripts/trazabilidad.py
```
