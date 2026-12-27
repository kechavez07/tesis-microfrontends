# openspec — especificaciones del sistema (SDD)

Este directorio es la **fuente de verdad del comportamiento**. El código existe para cumplir estos escenarios, y las pruebas demuestran que los cumple.

```
openspec/
├── config.yaml                 # modo openspec, strict_tdd, patrón de IDs, comandos de prueba
├── specs/<capacidad>/spec.md   # comportamiento vigente (lo ya acordado)
└── changes/<cambio>/           # una propuesta en curso (una funcionalidad o un issue grande)
    ├── proposal.md             # por qué y qué
    ├── design.md               # cómo (servicios, contratos, riesgos)
    ├── tasks.md                # tareas por servicio con dependencias
    └── specs/<capacidad>/spec.md   # escenarios nuevos o modificados (delta)
```

## Capacidades y prefijos

| Capacidad | Prefijo | Diagramas | Escenarios |
|---|---|---|---|
| `autenticacion` | AUT | 3, 8 | 24 |
| `biometria` | BIO | 3, 6, 7 | 36 |
| `sesion` | SES | 4, 8 | 19 |
| `autorizacion-interna` | TOK | 4 | 21 |
| `composicion-frontend` | FE | 2 | 23 |
| `plataforma` | PLT | 2, 10 | 11 |
| `academico` | ACA | 4, 6 | 13 |
| `biblioteca` | BIB | 4, 6 | 12 |
| `administracion` | ADM | 5, 8 | 10 |

Una capacidad nueva entra como un cambio en `changes/` antes de programarla.

## Ciclo SDD → ATDD → TDD

1. **Especificar.** `arquitecto` (o `/sdd-new <cambio>` de Gentle AI en modo openspec) crea `changes/<cambio>/` con propuesta, diseño, tareas y escenarios `[ID]` en formato GIVEN/WHEN/THEN. Se revisa y fusiona como PR propio.
2. **Aceptación primero (ATDD).** `qa-aceptacion` ejecuta `scripts/generar_aceptacion.py` y deja una prueba `test.fixme` por escenario de nivel `aceptacion`. La trazabilidad exige que existan antes del código.
3. **TDD por servicio.** Cada trabajador, en su rama, quita `.fixme` de sus escenarios (RED), escribe pruebas unitarias o de integración con el ID en el nombre (`test_aut_005_hash_ficticio`, `it('[TOK-003] …')`), implementa lo mínimo (GREEN), triangula y refactoriza.
4. **Verificar.** `revisor-seguridad` revisa el diff; el CI ejecuta las pruebas de cada servicio tocado y `scripts/trazabilidad.py`.
5. **Archivar.** Al fusionar, los escenarios del delta pasan a `specs/` y el cambio se mueve a `changes/archive/`.

## Reglas
- Un escenario por comportamiento observable. Nada de "funciona correctamente".
- Los IDs no se reutilizan; un escenario retirado se marca `(retirado)` en su título mientras alguna prueba lo cite. Cuando la prueba se borra, el escenario se elimina; su ID sigue ocupado y consta en el cambio archivado que lo retiró.
- Cambiar un escenario vigente requiere un cambio en `changes/` y, si afecta una decisión D1–D12, un ADR.
- `python3 scripts/trazabilidad.py --escribir` genera `docs/evidencias/trazabilidad.md`: es la evidencia para el capítulo de validación de la tesis.
