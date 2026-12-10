# Propuesta: AUT-006 no registra intento si la petición se rechaza antes de evaluar la credencial

- **Issue:** #143
- **ADR:** ninguno. No cambia ninguna decisión D1–D12: aclara el alcance de un escenario vigente con el comportamiento que ya fija el contrato.
- **Decisiones que toca:** D11 (registro de intentos), R14 (errores genéricos).

## Problema

[AUT-006] dice que «cualquier intento de contraseña, rostro o TOTP» inserta `intento_autenticacion`. `auth-svc` (PR #132) rechaza algunas peticiones de `POST /password` antes de evaluar la credencial y no inserta nada:

- token interno inválido → 401;
- cuerpo que no cumple el esquema → 400 `solicitud_invalida`;
- verificador Argon2id saturado (no hubo hueco a tiempo) → 503 `servicio_no_disponible`.

En los tres casos no hay credencial evaluada, y `resultado_intento` no tiene un valor que los represente; registrarlos como `FALLO_CREDENCIAL` haría que la saturación contara para el bloqueo de [AUT-013]. El escenario, leído a la letra, contradice ese comportamiento, y `auth-svc.yaml` no declaraba ni el 400 ni el 503 de `/password`.

## Alcance

1. [AUT-006] modificado sin cambio de ID: añade que una petición rechazada antes de evaluar la credencial (401 por token, 400 por esquema, 503 por saturación) no inserta `intento_autenticacion`, y que la saturación responde igual exista o no la cuenta, y esté activa, inactiva o bloqueada.
2. `contracts/openapi/auth-svc.yaml`: `POST /password` declara 400 `solicitud_invalida` y 503 `servicio_no_disponible`.

## Fuera de alcance

- Cambiar `resultado_intento` o añadir un valor para la saturación.
- Las pruebas de `auth-svc`: ya cubren el comportamiento (`test_aut_006_una_llamada_rechazada_antes_de_la_credencial_no_es_un_intento` y `test_r14_saturado_responde_503_sin_sesion_ni_intento`).

## Escenarios

**Modificado sin cambio de ID** (delta en `specs/autenticacion/spec.md`): `AUT-006`, nivel `servicio`. `AUT-004` y `AUT-005`, del mismo requisito, no cambian. No hay IDs nuevos.
