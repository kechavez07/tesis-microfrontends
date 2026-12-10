---
paths:
  - "contracts/**"
  - "openspec/**"
  - "docs/adr/**"
  - "docs/arquitectura/**"
---

# Aprendizajes del rol arquitecto

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`

- 2026-12-09 · #143 · Un cambio SDD se archiva antes de su implementación, no después: `trazabilidad.py` solo lee `openspec/specs/` y rechaza un `[ID]` que no esté allí, así que esperar a cerrar las tareas bloquea sus propias pruebas.
