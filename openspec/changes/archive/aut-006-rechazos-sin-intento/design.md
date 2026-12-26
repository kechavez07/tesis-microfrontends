# Diseño: AUT-006 no registra intento si la petición se rechaza antes de evaluar la credencial

## Servicios afectados

- `auth-svc`: ningún cambio de código; el comportamiento ya existe (PR #132, `app/main.py`, manejadores de `RequestValidationError` y `VerifierSaturated`).
- `bff`: ninguno en este cambio. Cómo traduce el 503 de `auth-svc` al navegador lo fija `bff-auth.yaml` (502 `error_interno`, también issue #143).

## Flujo de `POST /password` en `auth-svc`

1. Token interno (TOK-016). Si falla → 401, sin intento.
2. Esquema del cuerpo. Si falla → 400 `solicitud_invalida`, sin intento.
3. Hueco en el verificador Argon2id (como máximo N verificaciones a la vez). Si no llega a tiempo → 503 `servicio_no_disponible`, sin intento, sin fila `sesion`, con log `password_saturated` y su `correlation_id` (R11). El 503 y su plazo no dependen de que la cuenta exista, ni de que esté activa, inactiva o bloqueada, así que no revela nada (AUT-004).
4. Verificación de la credencial → siempre inserta `intento_autenticacion` (AUT-006).

## Contratos

- `contracts/openapi/auth-svc.yaml` 0.2.0: añade a `POST /password` las respuestas 400 y 503. Es aditivo: el `bff` ya trata cualquier respuesta no descrita como error genérico.

## Riesgos y mitigaciones

- **Saturación usada para ocultar fuerza bruta.** Un atacante que satura no prueba contraseñas: el 503 llega antes de verificar. El límite por cuenta (AUT-013) sigue contando solo los fallos reales.
- **Pérdida de visibilidad.** La saturación queda en el log `password_saturated` con `correlation_id`, aunque no en `intento_autenticacion`.

## Diagramas afectados

Ninguno. El diagrama 3 no detalla los rechazos previos a la verificación.
