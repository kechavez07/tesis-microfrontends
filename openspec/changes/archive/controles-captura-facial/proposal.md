# Propuesta: IDs para los controles 1–4 de la captura facial y respuesta cuando fallan

- **Issue:** #193 (surge de #68, `bio-svc`)
- **ADR:** ADR-0024 (un control fallido es una decisión, no un error de autorización). No cambia ninguna decisión D1–D12: da ID a controles ya acordados en `docs/arquitectura/alcance-funcional.md` y fija cómo se responde cuando fallan.
- **Decisiones que toca:** D9 (decisión en el servidor), D10 (sin datos biométricos en la respuesta), D11 (contadores y bloqueos), R14 (errores genéricos).

## Problema

1. Los controles 1–4 de la captura (exactamente una cara, sin celular, sin mascarilla ni gafas de sol, gesto del reto) están en `alcance-funcional.md`, pero ningún escenario los nombra. `bio-svc` no puede citar un ID en sus pruebas (`scripts/trazabilidad.py`).
2. `auth-bio.yaml` dice que `POST /verificaciones` responde 200 con `DecisionVerificacion`, pero no dice qué valores lleva cuando falla un control 1–3, ni si en su lugar debe responder un error genérico o un 403. Además, `puntaje` es obligatorio y numérico, y con el corte al primer fallo ArcFace no se ejecuta: no hay distancia que devolver.

## Decisión

- Un control fallido es una **decisión**, no un error de autorización: `bio-svc` responde **200** con `pad_ok`, `reto_ok` y `match` en `false` para todo control fallido o no ejecutado, y `puntaje: null` si ArcFace no se ejecutó.
- **Nunca 403.** El 403 está reservado a la autorización y al estado (BIO-028) y **no cuenta como fallo facial**. Si un control fallido respondiera 403, un atacante podría repetir capturas con un celular o una máscara sin acumular fallos ni llegar al bloqueo de D11.
- `auth-svc` lo trata como cualquier otra verificación no superada: registra `FALLO_PAD`, cuenta el fallo y el navegador recibe el mismo 401 genérico de BIO-005, sin saber qué control falló.
- En el enrolamiento, el 422 ya existente lleva `motivo` (solo para la auditoría): `FALLO_CALIDAD` para los controles 1 y 3, `FALLO_PAD` para los controles 2 y 5, `FALLO_GESTO` para el 4.

## Alcance

1. Requisito nuevo «Controles de la captura en orden» en `biometria` con los escenarios [BIO-030]..[BIO-036].
2. `contracts/openapi/auth-bio.yaml` 0.3.0: `puntaje` admite `null`; se documenta el valor de cada campo según el control fallido y el `motivo` del 422 de enrolamiento.
3. `contracts/openapi/auth-svc.yaml` y `bff-auth.yaml`: el 401 de `face/verify` cita los controles 1–4 y deja explícito que nunca es 403.

## Fuera de alcance

- Añadir campos a `DecisionVerificacion` (BIO-006 sigue igual: solo cuatro campos).
- Ampliar `resultado_intento` de `auth-svc` con `FALLO_GESTO` o `FALLO_CALIDAD` (exigiría una migración; hoy BIO-005 ya registra el gesto como `FALLO_PAD`).
- Los adaptadores reales de MediaPipe y Silent-Face (#88) y los lentes de receta: se prueban con controles inyectados, porque R8 prohíbe imágenes faciales en fixtures.

## Escenarios

**Nuevos** (delta en `specs/biometria/spec.md`), todos de nivel `servicio`: `BIO-030`..`BIO-036`. No se modifica ningún escenario vigente.
