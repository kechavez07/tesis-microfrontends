# ADR-0024: Un control de la captura fallido es una decisión, no un error de autorización

- **Estado:** aceptado
- **Fecha:** 2026-12-13
- **Decisiones afectadas:** D9 (decisión en el servidor), D10 (sin datos biométricos en la respuesta), D11 (contadores y bloqueos); R14
- **Diagramas afectados:** 3 (verificación facial, pasos 12–22) y 7 (enrolamiento), sin cambio de flujo

## Contexto

`bio-svc` evalúa la captura en orden y se detiene en el primer fallo: una cara, sin celular, sin mascarilla ni gafas de sol, gesto, PAD y ArcFace (`docs/arquitectura/alcance-funcional.md`). `auth-bio.yaml` 0.2.1 decía que `POST /verificaciones` responde 200 con `DecisionVerificacion`, pero no qué valores lleva cuando falla un control 1–3, ni si debe responder un error genérico o 403. Además `puntaje` era un número obligatorio, y con el corte al primer fallo ArcFace no se ejecuta (issue #193).

## Decisión

Un control fallido responde 200 con `DecisionVerificacion` (todo control fallido o no ejecutado en `false`, `puntaje: null` si ArcFace no se ejecutó) y `auth-svc` lo cuenta como fallo facial con el mismo 401 genérico al navegador. En el enrolamiento, el 422 existente lleva `motivo` por control. Nunca 403.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| 403 `FORBIDDEN` desde `bio-svc` | El 403 de `face/verify` significa «no se evaluó» (BIO-028) y no cuenta como fallo. Un atacante podría repetir capturas con un celular o una máscara sin acumular fallos ni llegar al bloqueo de D11. |
| 4xx genérico desde `bio-svc` | Mezcla «captura rechazada» con «petición mal formada» o «token inválido»; `auth-svc` no sabría si contar el fallo. |
| Añadir `motivo` a `DecisionVerificacion` | Amplía la respuesta que BIO-006 limita a cuatro campos, y `auth-svc` no lo necesita: registra `FALLO_PAD` para cualquier control 1–5 (como BIO-005 ya hace con el gesto). |
| `puntaje` con un valor centinela (p. ej. 2) | Un número falso entraría en la auditoría (`puntaje_match`) y en las métricas de τ. |

## Consecuencias

- `contracts/openapi/auth-bio.yaml` 0.3.0: `puntaje` es `number | null`. Incompatible para quien asumiera número; hoy `auth-svc` aún no consume `/verificaciones`.
- `auth-svc.yaml` y `bff-auth.yaml` 0.3.1: solo descripciones.
- Escenarios BIO-030..036 (cambio archivado `controles-captura-facial`).
- Riesgo residual: el corte al primer fallo hace que una captura rechazada en el control 1 responda antes que una rechazada en el PAD. El cuerpo no lo revela; el tiempo sí podría. Se acepta por coste de CPU y se mide en las pruebas de carga.
