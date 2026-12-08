---
paths:
  - "services/auth-svc/**"
---

# Aprendizajes del rol auth-python

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`

- 2026-12-08 · #63 · `migrations/env.py` ignora `DATABASE_URL` (R12), pero `scripts/ci_migraciones_sobre_base.sh` solo pasa esa variable: hasta que `infra` pase `DB_*`, ese job falla en los PR de `auth-svc` una vez que `develop` tenga su código.
- 2026-12-08 · #63 · La trazabilidad solo lee `openspec/specs/`: un ID que viva en `openspec/changes/` no puede citarse entre corchetes en una prueba hasta que el cambio se archive.
- 2026-12-08 · #63 · Un `\ud800` en la contraseña es JSON válido pero Argon2 no lo codifica: sin validación en la entrada responde 500 y el intento no se registra.

