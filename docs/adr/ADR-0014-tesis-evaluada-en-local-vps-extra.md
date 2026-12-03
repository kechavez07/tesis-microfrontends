# ADR-0014: La tesis se evalúa en local; el VPS con CD desde `main` es un extra fuera de la tesis

- **Estado:** Aceptado
- **Fecha:** 2026-12-02 (aceptado el 2026-12-02)
- **Decisiones afectadas:** D6 y D12 (Compose, redes, secretos y bases) no cambian. Cambia el papel del VPS descrito en ADR-0010 (§Contexto: «despliegue en un VPS con Docker Compose»).
- **Diagramas afectados:** 10 (despliegue: nodo local con Docker Compose) y su sección de `docs/arquitectura/arquitectura_diagramas_tesis.md`.
- **Modifica:** ADR-0010 solo en su papel del VPS. ADR-0010 no se reescribe: recibe en su cabecera «Modificada por ADR-0014».

## Contexto

ADR-0010 describe un despliegue en un VPS con Docker Compose, con CD desde `main`. La tesis, en cambio, se evalúa entera en local: un solo equipo con todos los componentes en Docker (Limitaciones, p. 19; Población y muestra, pp. 48–50). El VPS no se mide ni se presenta como entorno de evaluación. La documentación mezcla ambos y llama «producción» al VPS, lo que sugiere que la evaluación ocurre allí.

## Decisión

1. La tesis se evalúa en un equipo local con el compose base, sin el override de desarrollo: en la evaluación solo edge-proxy publica puertos (R5/D6). `docker-compose.dev.yml`, que publica las bases en 127.0.0.1, es solo para depurar y no se usa en ninguna medición. La orden concreta para levantar el entorno de evaluación se define en la fase 7 (integración del sistema completo: levantar todo con el compose de evaluación y verificar el repo en modo estricto).
2. El VPS con CD desde `main`, el rollback y los respaldos son un **extra fuera de la tesis**. En la documentación se llama «entorno de demostración (extra)»; no es «producción» ni entorno de evaluación.
3. Es el mismo Compose en ambos sitios. El flujo de ramas, `ci-ok` y los rulesets no cambian. Ningún resultado de la tesis se mide en el VPS.
4. Los nombres técnicos ya existentes (`docker-compose.prod.yml`, el Environment `production`, la etiqueta de imagen) no se renombran en este cambio; es una cuestión de redacción, no de contrato.
5. R5 (solo edge-proxy publica puertos) rige en los compose base, ci y prod. La única excepción es docker-compose.dev.yml, que publica las bases solo en 127.0.0.1 para depurar y nunca se usa en ninguna medición.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Evaluar la tesis en el VPS | Contradice el alcance escrito (equipo local) y haría depender los resultados de red y hardware del proveedor |
| Eliminar el VPS y el CD del repositorio | Se conserva como demostración: ya está construido y no condiciona la evaluación |
| Reescribir ADR-0010 | Un ADR aceptado no se reescribe: se añade esta decisión y una nota de cabecera |

## Consecuencias

- **Documentación:** `repositorio-y-cicd.md`, `docs/runbooks/despliegue-y-rollback.md`, `CLAUDE.md`, `infra/CLAUDE.md`, `infra/secrets/README.md`, el diagrama 10 y su sección del md pasan a decir «entorno de demostración (extra)» y a declarar que la evaluación es local (PR posteriores).
- **Código e infraestructura:** ninguno en este PR (`scripts/ci_compose.py` cambia en la tarea 5 y el Makefile en la fase 7). El CD, `cd.yml`, `rollback.yml` y `infra/vps/` siguen igual.
- **Riesgos:** un lector podría seguir tomando el VPS por entorno de evaluación; se mitiga con la nota inicial en los documentos de CI/CD y despliegue.
- **ADR-0010:** solo cambia su cabecera («Modificada por ADR-0014»); el cuerpo queda intacto.
- **Excepción de `docker-compose.dev.yml`:** El R5 del CLAUDE.md raíz cita esta excepción (tarea 3); scripts/ci_compose.py comprueba que dev.yml solo publica en 127.0.0.1 y solo las bases (tarea 5).
- **Fase 7 (integración del sistema completo: levantar todo con el compose de evaluación y verificar el repo en modo estricto):** un objetivo de Makefile (por ejemplo, `make up-eval`) que levante el compose base sin dev.yml.
