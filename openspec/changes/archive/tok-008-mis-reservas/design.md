# Diseño: TOK-008 usa el nombre del contrato, `misReservas`

## Servicios afectados

Ninguno. `biblioteca-svc` ya sirve `misReservas` filtrada por el `sub` del token interno.

## Flujo

Sin cambios: `POST /graphql/biblioteca` → `bff` → `biblioteca-svc`, que devuelve solo las reservas de `sub`.

## Contratos

Sin cambios. `contracts/graphql/biblioteca.graphql` es la referencia del nombre.

## Riesgos y mitigaciones

- **El título de la prueba de aceptación deja de coincidir con el del escenario.** `scripts/trazabilidad.py` busca solo el ID, así que no falla. `qa-aceptacion` lo ajusta cuando le convenga (tarea 2).

## Diagramas afectados

Diagrama 4 (propagación de la sesión): usa «Mis préstamos» y `query MisPrestamos` como ejemplo, en el texto y en las fuentes 04a y 04b. No se cambia aquí; el flujo que describe es correcto.
