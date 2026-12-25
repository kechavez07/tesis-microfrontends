# Propuesta: TOK-008 usa el nombre del contrato, `misReservas`

- **Issue:** #357
- **ADR:** ninguno. No cambia ninguna decisión D1–D12.
- **Decisiones que toca:** D5 (autorización por propiedad), D7 (contrato GraphQL por módulo), sin cambios.

## Problema

[TOK-008] pide consultar `MisPrestamos`, una operación que no existe. `contracts/graphql/biblioteca.graphql` define `misReservas` y el tipo `Reserva`; no hay préstamos en el contrato ni en `docs/arquitectura/alcance-funcional.md`.

## Alcance

[TOK-008] modificado sin cambio de ID: «préstamos» pasa a «reservas» y `MisPrestamos` a `misReservas`, también en el título. El comportamiento exigido es el mismo: cada estudiante recibe solo lo suyo.

## Fuera de alcance

- [TOK-009], que también habla de «un préstamo».
- El diagrama 4, que usa «Mis préstamos» como caso de ejemplo.
- [AUT-010] y [FE-022]: su propuesta espera la decisión de la persona.

## Escenarios

**Modificado sin cambio de ID** (delta en `specs/autorizacion-interna/spec.md`): `TOK-008`, nivel `aceptacion`. No hay IDs nuevos.
