---
paths:
  - "**/*.spec.ts"
  - "**/*.spec.tsx"
  - "**/*.test.ts"
  - "**/*.test.tsx"
  - "**/test_*.py"
  - "**/tests/**"
  - "**/src/test/**"
  - "tests/acceptance/**"
---

# Reglas de pruebas (TDD y trazabilidad)

## El ID del escenario va en la prueba
`scripts/trazabilidad.py` busca `[PREF-NNN]` en los archivos de prueba. Ponlo así en cada stack:

| Stack | Forma |
|---|---|
| Playwright / Vitest / Jest | `it('[TOK-003] rechaza aud de otro servicio', …)` |
| Angular (Jasmine/Jest) | `it('[SES-010] emite session:ended ante 401', …)` |
| pytest | `def test_aut_005_hash_ficticio():` con docstring `"""[AUT-005] …"""` |
| JUnit 5 | `@DisplayName("[TOK-009] estudiante no ve calificaciones ajenas")` |
| PHPUnit / Pest | `/** [TOK-008] … */` encima del método, o `it('[TOK-008] …')` en Pest |

Una prueba puede cubrir varios IDs; un ID puede tener pruebas en varios servicios (por ejemplo, los TOK-003 a TOK-007 en cada consumidor).

## Ciclo
1. **RED:** la prueba se escribe antes que el código y se ejecuta para verla fallar por la razón esperada.
2. **GREEN:** el código mínimo que la hace pasar.
3. **TRIANGULATE:** un segundo caso (normalmente uno de fallo) que impide una implementación trivial.
4. **REFACTOR** con todo en verde.

La puerta TDD (hook `Stop`) avisa si cambias código de una carpeta sin tocar ninguna prueba de esa carpeta.

## Qué no se hace
- Pruebas que no fallarían si se borrara el código que prueban.
- Mocks del contrato que no coinciden con `contracts/`.
- Desactivar o saltar una prueba para que el CI pase. Una prueba pendiente lleva `fixme`/`skip` y sigue apareciendo como PENDIENTE en la trazabilidad.
- Datos biométricos reales: solo sintéticos generados en la prueba.
