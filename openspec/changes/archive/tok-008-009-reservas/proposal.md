# Propuesta: TOK-008 y TOK-009 hablan de reservas, como el contrato

- **Issue:** #357
- **ADR:** ninguno. No cambia ninguna decisión D1–D12.
- **Decisiones que toca:** D5 (autorización por propiedad), D7 (contrato GraphQL por módulo), sin cambios.

## Problema

[TOK-008] pide consultar `MisPrestamos` y [TOK-009] pide «un préstamo», pero los préstamos no existen: `contracts/graphql/biblioteca.graphql` define `misReservas` y el tipo `Reserva`, y `docs/arquitectura/alcance-funcional.md` solo contempla reservas. El diagrama 4 usa el mismo ejemplo desfasado.

## Alcance

1. [TOK-008] y [TOK-009] modificados sin cambio de ID: «préstamo» pasa a «reserva» y `MisPrestamos` a `misReservas`. El comportamiento exigido es el mismo.
2. Diagrama 4: el caso de ejemplo pasa a «Mis reservas», en el texto y en las fuentes 04a y 04b.
3. Diagramas 2 (descripción de `mf-biblioteca`) y 6 (ejemplo de `permiso.codigo`): «reservas» en vez de «préstamos».

## Fuera de alcance

- Código y contratos: ya usan `reserva`.

## Escenarios

**Modificados sin cambio de ID** (delta en `specs/autorizacion-interna/spec.md`): `TOK-008` (`aceptacion`) y `TOK-009` (`servicio`). No hay IDs nuevos.
