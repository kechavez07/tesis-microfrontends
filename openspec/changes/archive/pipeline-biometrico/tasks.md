# Tareas: pipeline biométrico (ADR-0017) y claim ausente en TOK-018

| # | Tarea | Área | Rol | Escenarios | Depende de | Estado |
|---|---|---|---|---|---|---|
| 1 | ADR-0017, delta de TOK-018 aplicado a `openspec/specs/`, diagramas 3 y 7 | `docs/`, `openspec/` | `arquitecto` | TOK-018 | — | Hecho en el PR de la issue #83 |
| 2 | Decidir el control 2 (ADR-0017, «Punto abierto») | — | persona | BIO-031 | 1 | Pendiente |
| 3 | Impedir que la imagen de `bio-svc` con pesos llegue a un registro público | `.github/` | `infra` | — | 1 | Pendiente, antes de #88 |
| 4 | Pesos fijados por hash y dependencias de `mediapipe` | `services/bio-svc` | `biometria` | BIO-007, BIO-017 | 2, 3 | Pendiente (#88) |
| 5 | Adaptadores reales de los controles 1–5 y umbrales | `services/bio-svc` | `biometria` | BIO-030..033, BIO-035 | 4 | Pendiente (#68) |

El cambio se crea y se archiva en el mismo PR, como `controles-captura-facial`: la única modificación de la spec ya está implementada y probada.
