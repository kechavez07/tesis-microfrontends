# ADR-0021: τ es un umbral sobre la distancia coseno de ArcFace

- **Estado:** Aceptado
- **Fecha:** 2026-12-10
- **Decisiones afectadas:** D9 (comparación ArcFace con umbral τ). Aclara ADR-0013 sin cambiar su decisión.
- **Diagramas afectados:** 3 (secuencia del login biométrico, paso 21), 5 (DFD, flujo F10: significado de `puntaje`), 6 (`intento_autenticacion.puntaje_match`)
- **Issue:** #158

## Contexto

Los documentos definen τ de dos formas opuestas:

- `docs/arquitectura/alcance-funcional.md` (control 6): ArcFace con DeepFace, **distancia** coseno, «aceptar si la distancia ≤ τ».
- ADR-0013, el paso 21 del diagrama 3, [BIO-004] y `contracts/openapi/auth-svc.yaml`: «**similitud** ≥ τ».
- `contracts/openapi/auth-bio.yaml` acota `puntaje` a [−1, 1], el rango de una similitud.

DeepFace con `model_name="ArcFace"` y `distance_metric="cosine"` devuelve una distancia (`1 − similitud`, en [0, 2]) y acepta cuando `distance <= threshold`. `BIO_UMBRAL_TAU` toma el valor provisional de ese umbral por defecto. Si `bio-svc` aplicara «similitud ≥ τ» con ese valor, rechazaría a usuarios legítimos y aceptaría a impostores con baja similitud.

## Decisión

1. τ es un umbral sobre la **distancia coseno** de ArcFace calculada por DeepFace: `match = distancia ≤ τ`.
2. `puntaje` (respuesta de `bio-svc`, [BIO-006]) e `intento_autenticacion.puntaje_match` contienen esa **distancia**, en [0, 2]; un valor menor indica más parecido.
3. La calibración de ADR-0013 no cambia: τ es la distancia que da FMR 1/10 000 en LFW. `BIO_UMBRAL_TAU` sigue validándose en (0, 1); un τ calibrado más estricto que el valor por defecto queda por debajo de él.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Mantener «similitud ≥ τ» y convertir (`similitud = 1 − distancia`) | Obliga a invertir el valor por defecto de DeepFace y la curva de calibración; cada lector tendría que recordar la conversión. La herramienta fijada trabaja en distancia. |
| Exponer las dos magnitudes | Dos números para la misma decisión; más superficie en un contrato que debe ser mínimo ([BIO-006]). |

## Consecuencias

- **Escenarios:** [BIO-004] pasa de «similitud ≥ τ» a «distancia coseno ≤ τ», sin cambio de sentido (cambio `modulos-de-negocio`, sección «Alineación»).
- **Contratos:** `auth-bio.yaml` 0.2.1 acota `puntaje` a [0, 2] y lo describe como distancia; `auth-svc.yaml` 0.2.1 corrige la descripción de la respuesta 200 de `/face/verify`.
- **Documentos:** paso 21 del diagrama 3 en `docs/arquitectura/arquitectura_diagramas_tesis.md` y en sus fuentes `docs/arquitectura/diagramas/03-login-biometrico/03c-verificacion.json` y `docs/arquitectura/diagramas/00-presentacion-tutor/fuentes/03c-verificacion.json`; ADR-0013 enlaza a este ADR y usa la misma magnitud.
- **Código:** ninguno todavía; `bio-svc` aún no implementa la comparación. La tarea de comparación de `biometria` debe probar los dos lados del umbral (distancia = τ acepta; distancia > τ rechaza).

## Verificación de coherencia (2026-12-10)

Antes de aceptar este ADR se revisaron ADR-0013, `docs/arquitectura/alcance-funcional.md`, `docs/arquitectura/arquitectura_diagramas_tesis.md` (paso 21 del diagrama 3 y flujo F10), las fuentes JSON del diagrama 3, [BIO-004] en `openspec/specs/biometria/spec.md`, `contracts/openapi/auth-bio.yaml` (`puntaje` en [0, 2], `match = puntaje ≤ τ`), `contracts/openapi/auth-svc.yaml` y `services/bio-svc/CLAUDE.md`. Todos usan la distancia coseno con `≤ τ` o no fijan la magnitud. `intento_autenticacion.puntaje_match` es `NUMERIC(5,4)` y admite el rango [0, 2].

Pendiente fuera de la zona del `arquitecto`, sin efecto normativo:

- `tests/acceptance/specs/biometria.spec.ts` (prueba pendiente de [BIO-004], rol `qa-aceptacion`): el comentario WHEN aún dice «similitud ≥ τ»; debe copiar el texto vigente del escenario.
- `services/bio-svc/CLAUDE.md` (rol `biometria`): conviene que la línea del umbral diga «distancia coseno ≤ τ (ADR-0021)», para que la tarea de comparación no dependa de leer este ADR.
