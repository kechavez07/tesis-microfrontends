# Diseño: pipeline biométrico (ADR-0017) y claim ausente en TOK-018

## Servicios afectados

- `bio-svc`: sin cambios de comportamiento. `app/pipeline.py` ya ejecuta los controles en el orden de ADR-0017, y el caso «sin `creadas_antes`» ya está probado (`without_creadas_antes` en `tests/unit/test_suppression_token.py`).

## Flujo y contratos

Sin cambios. El flujo es el de `controles-captura-facial`, y `contracts/openapi/auth-bio.yaml` sigue en 0.3.0. ADR-0019 ya exige que el claim `creadas_antes` sea igual al parámetro; un claim ausente no puede serlo.

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| El control 2 rechaza a usuarios legítimos (falso positivo del spike #87) | Punto abierto en ADR-0017; el umbral es configuración |
| Publicar una imagen con pesos de uso no comercial | `docs/arquitectura/licencias-modelos.md`: resolver la publicación antes de #88 |

## Diagramas afectados

3 (paso 19 y su fuente `03c-verificacion.json`) y 7 (texto de los pasos 6–9).
