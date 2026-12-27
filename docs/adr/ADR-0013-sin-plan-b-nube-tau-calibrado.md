# ADR-0013: Sin plan B en la nube para la detección de vida; τ calibrado

- **Estado:** Aceptado
- **Fecha:** 2026-12-02 (aceptado el 2026-12-02)
- **Decisiones afectadas:** D9 (biometría como segundo factor decidido en el servidor): se elimina el «Plan B condicional» y el umbral τ deja de estar pendiente. D10 (solo embeddings cifrados, sin imágenes fuera del servidor) no cambia; esta decisión la refuerza.
- **Diagramas afectados:** 00, 01, 03c, 05, 07, 07a, 07b, 10 y 10a: sin el sistema externo AWS (contexto), sin la entidad externa E3 ni el flujo F18 (DFD), sin `net-egress` en `bio-svc` (despliegue) y sin τ «pendiente» (secuencias de verificación y enrolamiento); más la tabla de pendientes de `docs/arquitectura/arquitectura_diagramas_tesis.md`. Quitar «propuesta» de las tecnologías decididas y declarar la evaluación en local no son de este ADR (ADR-0014, tarea 2).
- **Modifica:** D9. No reemplaza ningún ADR.
- **Aclarado por:** ADR-0021 (τ es un umbral sobre la distancia coseno: `distancia ≤ τ`; la redacción de este ADR ya usa esa magnitud).

## Contexto

D9 preveía un plan B: si el spike S3 resultaba «no-go», la detección de vida pasaría a AWS Rekognition Face Liveness y `bio-svc` recibiría `net-egress`. El umbral τ de ArcFace y el resultado de PAD figuraban como pendientes con un go/no-go al final de S3.

El autor ha cerrado ambas cuestiones:

1. **La detección de vida es solo local**: PAD pasivo con Silent-Face más el reto activo con nonce. No hay servicio de liveness en la nube.
2. **τ es un parámetro de configuración de `bio-svc`**, calibrado con LFW para una tasa de falsas coincidencias (FMR) de 1/10 000 —método de calibración en el capítulo III de la tesis (pp. 50 y 55–56); los resultados se reportan en el capítulo V—. PAD se mide con APCER y BPCER. Ninguno de los dos es una decisión pendiente.

Además, la limitación de `bio-svc` a la red `net-bio` (escenario PLT-004) solo admitía `net-egress` «si hay un ADR del plan B». Esa excepción ya no tiene objeto.

## Decisión

No existe plan B en la nube para la detección de vida: no se integra AWS Face Liveness ni ningún otro servicio externo de liveness. `bio-svc` y `bio-db` pertenecen únicamente a `net-bio`. El umbral τ es un parámetro configurable de `bio-svc`, calibrado con LFW en FMR 1/10 000; la comparación sigue exigiendo «distancia coseno ArcFace ≤ τ» (magnitud fijada por ADR-0021) y PAD y gesto superados (escenarios BIO-004 y BIO-005 sin cambios).

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Mantener AWS Face Liveness como plan B condicional | Añade un sistema externo, una transferencia de datos biométricos a un tercero (LOPDP, R8) y `net-egress` para `bio-svc`; contradice el alcance de la tesis, que se evalúa entera en local (ADR-0014) |
| Dejar τ y PAD como pendientes del spike S3 con go/no-go | La calibración con LFW y las métricas APCER/BPCER son un resultado de la evaluación (capítulo V), no una condición para decidir la arquitectura |
| Fijar τ como constante en el código | Impide recalibrar sin reconstruir la imagen y oculta el valor del resultado reportado; se mantiene configurable |

## Consecuencias

- **Contratos y escenarios:** PLT-004 se acota a «solo `net-bio`» mediante el cambio SDD `openspec/changes/sin-plan-b-nube/`. No cambia ningún otro escenario ni ID. BIO-004 y BIO-005 conservan su sentido; BIO-004 expresa la comparación como «distancia coseno ArcFace ≤ τ» (ADR-0021).
- **Código y configuración:** `bio-svc` no declara `net-egress`. `scripts/ci_compose.py` pasa a aceptar solo `net-bio` para `bio-svc` y `bio-db` (tarea del PR de infraestructura, con prueba que falle primero). El valor de τ sigue siendo configuración de `bio-svc`.
- **Documentación:** los diagramas, `arquitectura_diagramas_tesis.md`, `CLAUDE.md`, `services/bio-svc/CLAUDE.md`, `repositorio-y-cicd.md` y el comentario del compose se actualizan en PR posteriores. S3 deja de ser un go/no-go y pasa a ser calibración y medición (capítulo V). Quedan pendientes de S2 únicamente la carga de remotos y Next.js.
- **Seguridad:** desaparece una salida de red desde el enclave biométrico y una transferencia de datos biométricos a un tercero.
- **Riesgo residual:** si PAD no alcanzara un APCER/BPCER aceptable, la tesis lo reporta como resultado y limitación; no hay alternativa en la nube.
