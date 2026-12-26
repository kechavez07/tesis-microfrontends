# Diseño: ajustar AUT-010, FE-022 y BIO-032 a lo que hace la versión 1

## Servicios afectados

- `bio-svc` (#68): el adaptador de `no_occlusion` devuelve `true` si el Face Landmarker obtiene landmarks. El orden de los controles y las respuestas no cambian.
- `auth-svc`, `bff` y los módulos: ninguno.

## Flujo

Sin cambios de flujo. Una captura sin landmarks en algún fotograma falla en el control 3 y responde como hasta ahora.

## Retirada de AUT-010

`scripts/trazabilidad.py` falla si una prueba cita un ID que no está en las especificaciones, y también si un escenario de nivel `aceptacion` no tiene prueba. Por eso el retiro va en tres pasos:

1. Se marca `(retirado)` con nivel `servicio`. La trazabilidad pasa con el `test.fixme` y sin él.
2. `qa-aceptacion` borra el `test.fixme`.
3. `arquitecto` elimina el bloque de `openspec/specs/`. El total de escenarios baja en uno, así que el recuento de `CLAUDE.md` se actualiza en el mismo PR o `scripts/ci_docs.py` falla.

## Contratos

Sin cambios de esquema. `auth-bio.yaml` y `auth-svc.yaml` cambian solo las descripciones del control 3. `contracts/shell-api.md` mantiene la regla sobre diálogos.

## Riesgos y mitigaciones

- **Una captura con mascarilla o gafas de sol puede superar el control 3**, también al registrar el rostro. En el login decide después ArcFace. Se declara como limitación (ADR-0017).
- **`--estricto` (PR a `main`) rechaza AUT-010 mientras esté retirado.** El paso 3 lo resuelve sin tocar el script.
- **FE-022 también está en el delta de `composicion-web-components`.** Se cambia igual en los dos sitios, porque ese cambio exige que coincidan al archivarse.

## Diagramas afectados

- 3 (paso 19 y su copia en la presentación) y 7 (paso 6): control 3.
- 6 (`user_sessions`), 8 (ACTIVA → REVOCADA) y 9 (hallazgo #7): ya no dan por hecha la revocación al cambiar la contraseña.
- Las fuentes JSON del 7 no mencionan mascarilla ni gafas de sol: no cambian.
