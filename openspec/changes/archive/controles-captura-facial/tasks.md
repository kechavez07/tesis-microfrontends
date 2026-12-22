# Tareas: controles 1–4 de la captura facial y respuesta cuando fallan

| # | Tarea | Área | Rol | Escenarios | Depende de | Estado |
|---|---|---|---|---|---|---|
| 1 | Delta de `biometria`, `auth-bio.yaml` 0.3.0, descripciones de `auth-svc.yaml` y `bff-auth.yaml`; aplicar el delta a `openspec/specs/` y archivar el cambio | `openspec/`, `contracts/` | `arquitecto` | BIO-030..036 | — | Hecho en el PR de la issue #193 |
| 2 | Controles 1–3 en `check_capture` (orden y corte) y `DecisionVerificacion` según la tabla del diseño, con controles inyectados | `services/bio-svc` | `biometria` | BIO-030..033, BIO-035 | 1 | Pendiente (#68) |
| 3 | 422 de enrolamiento con `motivo` por control, sin crear plantilla | `services/bio-svc` | `biometria` | BIO-036 | 2 | Pendiente |
| 4 | Fallo de control como fallo facial: `FALLO_PAD`, contadores, 401 genérico y `puntaje_match` nulo | `services/auth-svc` | `auth-python` | BIO-034 | 1 | Pendiente |

El cambio se crea y se archiva en el mismo PR, como `aut-006-rechazos-sin-intento`: los IDs quedan en `openspec/specs/` para que `bio-svc` los cite ya.
