# Diseño: TOK-008 y TOK-009 hablan de reservas, como el contrato

## Servicios afectados

Ninguno. `biblioteca-svc` ya sirve `misReservas` filtrada por el `sub` del token interno.

## Flujo

Sin cambios: `POST /graphql/biblioteca` → `bff` → `biblioteca-svc`, que devuelve solo las reservas de `sub`.

## Contratos

Sin cambios. `contracts/graphql/biblioteca.graphql` es la referencia del nombre.

## Riesgos y mitigaciones

- **El título de la prueba de aceptación de [TOK-008] deja de coincidir con el del escenario.** `scripts/trazabilidad.py` busca solo el ID, así que no falla (tarea 2).

## Diagramas afectados

Diagrama 4: cambia el caso de ejemplo («Mis reservas», `query MisReservas`, `reserva.usuario_ref = sub`). El flujo es el mismo.

Diagramas 2 y 6: solo cambian la descripción de `mf-biblioteca` y el ejemplo de `permiso.codigo` (`biblioteca:reserva:crear`).
