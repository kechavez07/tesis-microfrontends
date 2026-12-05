# biometria — Delta del cambio `primer-ingreso-y-enrolamiento`

Fuente: ADR-0016 (enrolamiento facial obligatorio), issue #82, decisiones D9, D10/R8 y D11, diagrama 7 (paso 3 y fila «Revocación del consentimiento»). Contratos: `contracts/openapi/bff-auth.yaml` y `contracts/openapi/auth-svc.yaml` (0.2.0); `contracts/openapi/auth-bio.yaml` sin cambios (`DELETE /plantillas/{usuario_ref}` ya existe).

[BIO-019] (reto de enrolamiento desde `ACTIVA`, que sigue sirviendo para reenrolar) y [BIO-023] (reto en `PENDIENTE_ENROLAMIENTO`) no cambian. [BIO-012] se reescribe porque, tal como está, rechazaría el enrolamiento desde `PENDIENTE_ENROLAMIENTO`.

## ADDED Requirements

### Requisito: Aceptación de las condiciones
El sistema DEBE mostrar la versión vigente de las condiciones (consentimiento biométrico de D10) y DEBE registrar su aceptación en `consentimiento_biometrico` con versión, IP y hash de evidencia antes de cualquier captura. Solo DEBE aceptar la versión vigente.

#### Scenario: [BIO-024] Aceptar las condiciones registra el consentimiento
- **Nivel**: servicio
- **GIVEN** una sesión en `PENDIENTE_ENROLAMIENTO` con CSRF válido, de un usuario sin consentimiento vigente, y `GET /bff/auth/condiciones` que responde `{version: V, texto}`
- **WHEN** envía `POST /bff/auth/condiciones/aceptacion` con `{version: V}`
- **THEN** responde 204 y `auth-db` tiene un `consentimiento_biometrico` del usuario con `version_texto = V`, `otorgado_en` e `ip` no nulos, `evidencia_hash` de 64 caracteres y `revocado_en` nulo
- **AND** la sesión sigue en `PENDIENTE_ENROLAMIENTO`
- **AND** con una `version` distinta de V responde 400 `{error: "solicitud_invalida"}` y no se inserta ninguna fila

### Requisito: Revocación del consentimiento en «Mi cuenta»
Revocar el consentimiento DEBE revocarlo en el acto, revocar todas las sesiones del usuario, suprimir físicamente la plantilla en `bio-svc` y dejar auditoría. Si `bio-svc` no confirma la supresión, la revocación DEBE completarse igualmente para el usuario, `auth-svc` DEBE reintentar la supresión sin intervención del usuario hasta que `bio-svc` la confirme (D10, LOPDP) y NO DEBE emitir un reto de enrolamiento mientras quede pendiente. Con el consentimiento revocado, `auth-svc` NO DEBE llamar a `bio-svc` para un reto o una verificación de login, aunque la plantilla siga existiendo.

#### Scenario: [BIO-025] La revocación suprime la plantilla y cierra todas las sesiones
- **Nivel**: servicio
- **GIVEN** un usuario U con plantilla activa y consentimiento vigente, con dos sesiones `ACTIVA` (una de ellas obtenida al enrolar desde `PENDIENTE_ENROLAMIENTO`, con el `sid` regenerado) y una tercera en `PENDIENTE_ENROLAMIENTO` en otro navegador
- **WHEN** desde una de ellas envía `POST /bff/auth/consentimiento/revocacion` con CSRF válido
- **THEN** `auth-svc` pone `revocado_en` en el consentimiento, `rostro_enrolado = false` y `estado = REVOCADA` con `motivo_revocacion = REVOCACION_CONSENTIMIENTO` en todas las filas `sesion` de U, y llama a `DELETE /plantillas/{U}` de `bio-svc`
- **AND** al confirmar `bio-svc` la supresión, `consentimiento_biometrico.suprimida_en` no es nulo y quedan una `auditoria` `REVOCACION_CONSENTIMIENTO` y otra `SUPRESION_PLANTILLA`, ambas sin datos biométricos
- **AND** el `bff` responde 204 con `Set-Cookie: __Host-sid=; Max-Age=0`, `user_sessions:{U}` no existe o está vacío, no queda ninguna `sess:*` de U (ni la de `PENDIENTE_ENROLAMIENTO` ni la del `sid` anterior al enrolamiento) y la siguiente petición de cada una de las otras dos sesiones recibe 401
- **AND** sin `X-CSRF-Token` o con `Origin` ajeno responde 403 y no cambia nada en `auth-db`, `bio-db` ni `session-store`

#### Scenario: [BIO-026] Si bio-svc no confirma la supresión, la revocación se completa y la supresión queda pendiente
- **Nivel**: servicio
- **GIVEN** un usuario U con plantilla activa, consentimiento vigente, dos sesiones `ACTIVA` y `bio-svc` que no responde o responde 5xx a `DELETE /plantillas/{U}`
- **WHEN** envía `POST /bff/auth/consentimiento/revocacion` con CSRF válido
- **THEN** el `bff` responde 204 con `Set-Cookie: __Host-sid=; Max-Age=0`, ninguna `sess:*` de `user_sessions:{U}` existe y todas las filas `sesion` de U están en `REVOCADA` con `motivo_revocacion = REVOCACION_CONSENTIMIENTO`
- **AND** el consentimiento queda con `revocado_en` no nulo y `suprimida_en` nulo, y `rostro_enrolado = false`
- **AND** el siguiente `POST /password` de U responde `siguiente_factor: TOTP` y no `FACE`
- **AND** mientras `suprimida_en` sea nulo, `POST /face/enroll/challenge` de `auth-svc` vuelve a llamar a `DELETE /plantillas/{U}`; si falla, responde 503 `{error: "intente_mas_tarde"}` sin pedir reto a `bio-svc`, y si lo confirma, pone `suprimida_en` y sigue

#### Scenario: [BIO-027] La supresión pendiente se reintenta sin intervención del usuario
- **Nivel**: servicio
- **GIVEN** un usuario U con el consentimiento revocado, `suprimida_en` nulo y la plantilla todavía en `bio-db`, sin ninguna sesión ni petición de U
- **WHEN** `bio-svc` vuelve a responder 204 a `DELETE /plantillas/{U}`
- **THEN** en un plazo de 2 × `SUPRESION_REINTENTO_S` (60 s por defecto), sin ninguna petición del navegador, `bio-db` no tiene plantillas de U creadas antes de `revocado_en`, `suprimida_en` no es nulo y queda una `auditoria` `SUPRESION_PLANTILLA` sin datos biométricos
- **AND** el `revocado_en` original no cambia, y una ejecución más del reintento no llama otra vez a `bio-svc` ni cambia `suprimida_en`
- **AND** mientras `bio-svc` siga fallando, cada intento queda en el log de `auth-svc` con su `correlation_id`, y `suprimida_en` sigue nulo

#### Scenario: [BIO-029] Un borrado que llega tarde no suprime la plantilla nueva
- **Nivel**: servicio
- **GIVEN** un usuario U que revocó su consentimiento en el instante T, con su plantilla anterior (`creada_en < T`) ya suprimida, que después dio un consentimiento nuevo y tiene una plantilla `ACTIVA` con `creada_en > T`
- **WHEN** llega a `bio-svc` un `DELETE /plantillas/U?creadas_antes=T` tardío, con un token de supresión válido o con un token del `bff` reenviado por `auth-svc`
- **THEN** responde 204 y la plantilla `ACTIVA` de U sigue en `bio-db` sin cambios
- **AND** si además quedara una plantilla de U con `creada_en < T`, esa misma petición la borra y conserva la nueva
- **AND** sin `creadas_antes` responde 400, y con un token de supresión cuyo claim `creadas_antes` sea distinto del parámetro responde 401; en los dos casos no se borra nada

#### Scenario: [BIO-028] Con el consentimiento revocado no hay login facial aunque la plantilla exista
- **Nivel**: servicio
- **GIVEN** un usuario U con el consentimiento revocado y la plantilla todavía en `bio-db` (supresión pendiente), y una presesión de U en `PENDIENTE_ROSTRO` creada antes de la revocación
- **WHEN** esa presesión llama a `POST /bff/auth/face/challenge` o a `POST /bff/auth/face/verify` con una captura que coincidiría con la plantilla
- **THEN** responde 403 `{error: "prohibido"}`, `auth-svc` no llama a `bio-svc` y no se emite ninguna aserción
- **AND** no cuenta como fallo facial: `fallos_rostro_consecutivos` y `fallos_rostro_acumulados` no cambian
- **AND** la misma presesión puede seguir con `POST /bff/auth/totp`

## MODIFIED Requirements

### Requisito: Enrolamiento controlado
El sistema DEBE exigir autenticación previa con `pwd` + `otp` (sesión `ACTIVA` o `PENDIENTE_ENROLAMIENTO`) y consentimiento explícito antes de capturar. En el caso de estudio, aceptar las condiciones y registrar el rostro es condición de acceso (ADR-0016): sin aceptarlas no se continúa, y TOTP sigue siendo el respaldo ante fallos del factor facial, no una forma de evitar el registro.

#### Scenario: [BIO-012] Enrolamiento sin autenticación se rechaza
- **Nivel**: aceptacion
- **WHEN** se llama a `/bff/auth/face/enroll` sin cookie, con solo `__Host-presid`, o con una sesión (`ACTIVA` o `PENDIENTE_ENROLAMIENTO`) cuyo `amr` no incluye `pwd` y `otp`
- **THEN** responde 401 (sin sesión o con presesión) o 403 (sesión con otro `amr`) y no se crea plantilla
- **AND** con una sesión `ACTIVA` o `PENDIENTE_ENROLAMIENTO` con `amr = ["pwd","otp"]`, consentimiento vigente y un reto de enrolamiento vigente, la petición llega a `bio-svc`

#### Scenario: [BIO-013] Sin aceptar las condiciones no hay captura ni se continúa
- **Nivel**: aceptacion
- **GIVEN** un usuario en `PENDIENTE_ENROLAMIENTO` que no aceptó el consentimiento vigente
- **WHEN** abre el enrolamiento en `mf-sso`
- **THEN** `mf-sso` no solicita la cámara y muestra las condiciones con solo dos acciones: «Aceptar» y «Cerrar sesión», sin ninguna opción de continuar con TOTP
- **AND** si no acepta, `GET /bff/session` sigue respondiendo `estado: "PENDIENTE_ENROLAMIENTO"` y `POST /graphql/<módulo>` responde 403

### Requisito: Protección de plantillas
(Sin cambios en el texto del requisito.)

#### Scenario: [BIO-018] Revocar el consentimiento elimina la plantilla y el siguiente ingreso exige registrarse
- **Nivel**: aceptacion
- **GIVEN** un usuario con rostro registrado y una sesión `ACTIVA`
- **WHEN** revoca su consentimiento en «Mi cuenta»
- **THEN** la plantilla se elimina físicamente de `bio-db`, queda auditoría y la sesión termina (la siguiente petición recibe 401)
- **AND** en el siguiente ingreso, la contraseña responde `siguiente_factor: TOTP` y, tras un TOTP válido, `GET /bff/session` responde `estado: "PENDIENTE_ENROLAMIENTO"` hasta que acepte las condiciones y registre el rostro
