# Diseño: controles 1–4 de la captura facial y respuesta cuando fallan

## Servicios afectados

- `bio-svc` (#68): `check_capture` ejecuta los controles 1–5 en orden y corta en el primer fallo; ArcFace (6) solo si pasan los cinco. `POST /verificaciones` construye `DecisionVerificacion` con la tabla de abajo; `POST /enrolamientos` responde 422 con el `motivo` de la tabla.
- `auth-svc`: al recibir `match=false` (sea cual sea la causa) registra `FALLO_PAD` si `pad_ok` o `reto_ok` es `false`, o `FALLO_MATCH` en otro caso; incrementa los dos contadores y aplica D11. `puntaje_match` se guarda nulo si `puntaje` es `null`.
- `bff`: sin cambios de código; traduce el 401 de `auth-svc` como hasta ahora.

## Orden de los controles (`alcance-funcional.md`)

| Orden | Control | Si falla: `pad_ok` | `reto_ok` | `match` | `puntaje` | `motivo` (enrolamiento) |
|---|---|---|---|---|---|---|
| 1 | Exactamente una cara | `false` | `false` | `false` | `null` | `FALLO_CALIDAD` |
| 2 | Sin celular | `false` | `false` | `false` | `null` | `FALLO_PAD` |
| 3 | Sin mascarilla ni gafas de sol | `false` | `false` | `false` | `null` | `FALLO_CALIDAD` |
| 4 | Gesto del reto | `false` | `false` | `false` | `null` | `FALLO_GESTO` |
| 5 | PAD (Silent-Face) | `false` | `true` | `false` | `null` | `FALLO_PAD` |
| 6 | ArcFace distancia ≤ τ | `true` | `true` | `false` | distancia | — |

Reglas: un control no ejecutado cuenta como no superado (fallo cerrado). `pad_ok` resume los controles 1, 2, 3 y 5 (captura válida y viva); `reto_ok`, el 4. Invariante: `match = true` ⇒ `pad_ok ∧ reto_ok ∧ puntaje ≤ τ`. El nonce se consume antes de evaluar (BIO-002), así que una captura rechazada no deja el reto reutilizable. El nombre del control fallido solo va al log interno de `bio-svc` con `correlation_id` (R11), nunca a la respuesta.

## Por qué no 403 ni un error genérico de `bio-svc`

- 403 en `face/verify` significa «no se evaluó» (BIO-028: consentimiento revocado) y no cuenta como fallo. Usarlo para un control fallido abriría un canal para probar suplantaciones sin límite (D11).
- Un 4xx genérico de `bio-svc` mezclaría «captura rechazada» con «petición mal formada» o «token inválido», y `auth-svc` no sabría si contar el fallo. El 200 con decisión mantiene una sola ruta para todo fallo biométrico.

## Contratos

- `contracts/openapi/auth-bio.yaml` 0.2.1 → 0.3.0: `DecisionVerificacion.puntaje` pasa a `number | null` (sigue siendo obligatorio). Es incompatible para un consumidor que asumiera número; hoy `auth-svc` aún no consume `/verificaciones`, así que no rompe nada desplegado.
- `contracts/openapi/auth-svc.yaml` y `contracts/openapi/bff-auth.yaml`: solo descripciones del 401 de `face/verify` (BIO-034).

## Riesgos y mitigaciones

- **Distinguir el control por la respuesta.** Las filas 1–4 son idénticas a propósito; solo la 5 y la 6 difieren, y el navegador nunca las ve (R14, BIO-034).
- **Falsos rechazos por oclusión** (lentes de receta). Se mide con los adaptadores reales en #88; aquí los controles se inyectan.
- **Tiempo de respuesta como canal lateral.** El corte al primer fallo hace más rápida una captura rechazada en el control 1 que en el 5. Lo acepta `alcance-funcional.md` (orden de lo barato a lo caro); el navegador no distingue el motivo por el cuerpo.

## Diagramas afectados

Diagrama 3 (pasos 12–22, verificación facial): sin cambio de flujo; los controles 1–4 forman parte de «PAD + reto activo». Diagrama 7 (enrolamiento): el 422 ya existente lleva el `motivo` de la tabla.
