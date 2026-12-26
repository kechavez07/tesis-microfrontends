# autenticacion — Delta del cambio `aut-006-rechazos-sin-intento`

Fuente: issue #143, decisión D11, R14. Contrato: `contracts/openapi/auth-svc.yaml` (`POST /password`, respuestas 400 y 503).

## MODIFIED Requirements

### Requisito: Respuestas uniformes sin enumeración
(Sin cambios en el texto del requisito.)

#### Scenario: [AUT-006] Cada intento queda registrado
- **Nivel**: servicio
- **WHEN** ocurre cualquier intento de contraseña, rostro o TOTP
- **THEN** se inserta `intento_autenticacion` con factor, resultado, IP y `correlation_id`, sin la contraseña ni el código
- **AND** una petición a `POST /password` de `auth-svc` rechazada antes de evaluar la credencial no es un intento y no inserta `intento_autenticacion`: con token interno inválido (401), con un cuerpo que no cumple el esquema (400 `{error: "solicitud_invalida"}`) o con el verificador Argon2id saturado (503 `{error: "servicio_no_disponible"}`)
- **AND** con el verificador saturado, la respuesta es la misma exista o no la cuenta, y esté activa, inactiva o bloqueada, no se crea la fila `sesion` y queda un log `password_saturated` con `correlation_id`
