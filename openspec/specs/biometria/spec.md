# biometria — Especificación

## Propósito
Segundo factor facial con detección de vida decidida en el servidor, enrolamiento controlado y protección de plantillas según la LOPDP. Fuente: diagramas 3, 6 y 7; decisiones D8–D11. Corrige los hallazgos #2, #3, #4, #6, #10 y #15 de LoginSWS.

## Requisitos

### Requisito: Reto de liveness con nonce de un solo uso
El sistema DEBE generar en el servidor un reto aleatorio con nonce de 60 s ligado al usuario y a la presesión, y DEBE consumirlo de forma atómica.

#### Scenario: [BIO-001] Reto emitido solo con sesión pendiente
- **Nivel**: aceptacion
- **GIVEN** una sesión `PENDIENTE_ROSTRO`
- **WHEN** solicita `POST /bff/auth/face/challenge`
- **THEN** recibe `{challenge_id, nonce, instruccion, expira_en}` con `expira_en` ≤ 60 s
- **AND** en `bio-db` solo se guarda `nonce_hash`

#### Scenario: [BIO-002] Nonce reutilizado se rechaza
- **Nivel**: servicio
- **GIVEN** un nonce ya consumido
- **WHEN** se envía una verificación con ese nonce
- **THEN** responde 409 genérico, registra `NONCE_INVALIDO` y cuenta como intento fallido

#### Scenario: [BIO-003] Nonce expirado o de otra presesión se rechaza
- **Nivel**: servicio
- **WHEN** el nonce expiró o pertenece a otro usuario o presesión
- **THEN** se rechaza igual que [BIO-002]

### Requisito: Decisión biométrica en el servidor
El sistema DEBE ejecutar PAD pasivo, verificación del gesto activo, control de calidad y comparación ArcFace en `bio-svc`. El cliente solo guía al usuario.

#### Scenario: [BIO-004] Verificación correcta activa la sesión
- **Nivel**: aceptacion
- **GIVEN** un usuario enrolado con una sesión pendiente y un reto vigente
- **WHEN** envía `multipart/form-data` a `/bff/auth/face/verify` con fotogramas que superan PAD, gesto y distancia coseno ArcFace ≤ τ (ADR-0021)
- **THEN** recibe `__Host-sid`, se elimina `__Host-presid` y la sesión tiene `amr = ["pwd","face"]`

#### Scenario: [BIO-005] Fallo de PAD o gesto devuelve respuesta genérica
- **Nivel**: servicio
- **WHEN** falla el PAD o el gesto no coincide
- **THEN** se registra `FALLO_PAD` y el cliente recibe "verificación no superada", sin indicar qué control falló

#### Scenario: [BIO-006] La respuesta de bio-svc no contiene datos biométricos
- **Nivel**: servicio
- **WHEN** `bio-svc` responde a `auth-svc`
- **THEN** el cuerpo contiene únicamente `pad_ok`, `reto_ok`, `match` y `puntaje`

#### Scenario: [BIO-007] Las imágenes nunca tocan disco
- **Nivel**: servicio
- **WHEN** `bio-svc` procesa una verificación o un enrolamiento
- **THEN** no se crea ni modifica ningún archivo en el sistema de archivos del contenedor

#### Scenario: [BIO-008] Las imágenes no viajan por GraphQL
- **Nivel**: aceptacion
- **WHEN** se intenta enviar una imagen como variable de una operación en `/graphql/*`
- **THEN** el `bff` la rechaza (tamaño o tipo) y no la reenvía a ningún servicio

### Requisito: Controles de la captura en orden
`bio-svc` DEBE ejecutar sobre los fotogramas, en este orden y deteniéndose en el primer fallo: (1) exactamente una cara, (2) sin celular, (3) sin mascarilla ni gafas de sol (los lentes de receta se permiten), (4) gesto del reto, (5) PAD y (6) ArcFace. Un control fallido es una decisión, no un error: en el login responde 200 con `DecisionVerificacion`, donde todo control fallido o no ejecutado vale `false` y `puntaje` es `null` si ArcFace no se ejecutó. `auth-svc` lo cuenta como fallo facial y el navegador no sabe qué control falló.

Cada control tiene un identificador interno estable, que `bio-svc` escribe solo en su log (campo `control` de los eventos `verificacion` y `enrolamiento`, R11) y nunca en una respuesta; `motivo` es el valor del 422 de `/enrolamientos` (BIO-036):

| # | Control | Identificador | `motivo` |
|---|---|---|---|
| 1 | Exactamente una cara | `single_face` | `FALLO_CALIDAD` |
| 2 | Sin celular | `no_phone` | `FALLO_PAD` |
| 3 | Sin mascarilla ni gafas de sol | `no_occlusion` | `FALLO_CALIDAD` |
| 4 | Gesto del reto | `gesture` | `FALLO_GESTO` |
| 5 | PAD | `liveness` | `FALLO_PAD` |
| 6 | ArcFace | — (no es un control de captura: decide `match`) | — |

#### Scenario: [BIO-030] Una captura sin exactamente una cara se rechaza
- **Nivel**: servicio
- **GIVEN** un reto `LOGIN` vigente y unos fotogramas donde alguno tiene cero caras o más de una
- **WHEN** `auth-svc` llama a `POST /verificaciones` de `bio-svc`
- **THEN** responde 200 `{pad_ok: false, reto_ok: false, match: false, puntaje: null}`
- **AND** no se ejecutan los controles 2 a 6 y el nonce queda consumido

#### Scenario: [BIO-031] Un celular en la imagen rechaza la captura
- **Nivel**: servicio
- **GIVEN** un reto `LOGIN` vigente y unos fotogramas con una sola cara donde se detecta un celular
- **WHEN** `auth-svc` llama a `POST /verificaciones`
- **THEN** responde 200 `{pad_ok: false, reto_ok: false, match: false, puntaje: null}`
- **AND** no se ejecutan los controles 3 a 6 y el nonce queda consumido

#### Scenario: [BIO-032] Una cara cubierta con mascarilla o gafas de sol se rechaza
- **Nivel**: servicio
- **GIVEN** un reto `LOGIN` vigente y unos fotogramas con una sola cara, sin celular, donde se detecta mascarilla o gafas de sol
- **WHEN** `auth-svc` llama a `POST /verificaciones`
- **THEN** responde 200 `{pad_ok: false, reto_ok: false, match: false, puntaje: null}`
- **AND** no se ejecutan los controles 4 a 6 y el nonce queda consumido

#### Scenario: [BIO-033] Un gesto distinto del reto rechaza la captura
- **Nivel**: servicio
- **GIVEN** un reto `LOGIN` vigente y unos fotogramas que superan los controles 1 a 3 pero no muestran los gestos del reto
- **WHEN** `auth-svc` llama a `POST /verificaciones`
- **THEN** responde 200 `{pad_ok: false, reto_ok: false, match: false, puntaje: null}`
- **AND** no se ejecutan el PAD ni ArcFace y el nonce queda consumido

#### Scenario: [BIO-034] Un control fallido cuenta como fallo facial y nunca responde 403
- **Nivel**: servicio
- **GIVEN** una presesión `PENDIENTE_ROSTRO` con consentimiento vigente, `fallos_rostro_consecutivos = n < 4` y `fallos_rostro_acumulados < 49`
- **WHEN** `POST /bff/auth/face/verify` recibe una captura que falla en cualquiera de los controles 1 a 5
- **THEN** `auth-svc` inserta `intento_autenticacion` con resultado `FALLO_PAD`, `fallos_rostro_consecutivos = n + 1`, `fallos_rostro_acumulados` aumenta en 1, y `puntaje_match` queda nulo
- **AND** el navegador recibe 401 `{error: "verificacion_no_superada"}`, con el mismo cuerpo sea cual sea el control que falló, y nunca 403
- **AND** sin `__Host-sid` nuevo; la presesión sigue en `PENDIENTE_ROSTRO`

#### Scenario: [BIO-035] Los controles se ejecutan en orden y ArcFace solo tras superar los cinco
- **Nivel**: servicio
- **GIVEN** controles inyectados que registran cada llamada
- **WHEN** `bio-svc` evalúa una captura que los supera todos, y luego una que falla en el control k (k = 1..5)
- **THEN** en la primera se llaman en el orden 1, 2, 3, 4, 5, 6 y `puntaje` es la distancia de ArcFace
- **AND** en la segunda solo se llaman los controles 1 a k; con k = 5 la respuesta es `{pad_ok: false, reto_ok: true, match: false, puntaje: null}`
- **AND** `match` es `true` solo si `pad_ok` y `reto_ok` son `true` y `puntaje ≤ τ`

#### Scenario: [BIO-036] En el enrolamiento, un control fallido responde 422 sin crear plantilla
- **Nivel**: servicio
- **GIVEN** un reto `ENROLAMIENTO` vigente y un usuario con una plantilla `ACTIVA` anterior
- **WHEN** `auth-svc` llama a `POST /enrolamientos` con una captura que falla en el control k
- **THEN** responde 422 `{resultado: "NO_SUPERADO", motivo}` con `motivo` = `FALLO_CALIDAD` si k es 1 o 3, `FALLO_PAD` si k es 2 o 5, y `FALLO_GESTO` si k es 4
- **AND** no se crea ninguna plantilla, la anterior sigue `ACTIVA` y el nonce queda consumido
- **AND** el navegador recibe en `POST /bff/auth/face/enroll` el mismo 422 genérico sea cual sea `motivo`

### Requisito: Límite de intentos
El sistema DEBE bloquear 30 s tras 5 fallos faciales consecutivos y deshabilitar la biometría tras 50 fallos acumulados.

#### Scenario: [BIO-009] Cinco fallos consecutivos bloquean 30 segundos
- **Nivel**: servicio
- **GIVEN** 4 fallos faciales consecutivos
- **WHEN** ocurre el quinto
- **THEN** `bloqueado_hasta = now() + 30 s` y una nueva solicitud de reto se rechaza hasta entonces

#### Scenario: [BIO-010] Cincuenta fallos acumulados deshabilitan la biometría
- **Nivel**: servicio
- **GIVEN** 49 fallos faciales acumulados
- **WHEN** ocurre el fallo 50
- **THEN** `biometria_deshabilitada = true`, se envía un correo y el siguiente login exige TOTP

#### Scenario: [BIO-011] Un acierto reinicia los fallos consecutivos
- **Nivel**: servicio
- **WHEN** la verificación facial es correcta
- **THEN** `fallos_rostro_consecutivos = 0` y `fallos_rostro_acumulados` no cambia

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

#### Scenario: [BIO-014] Coincidencia con otra cuenta no se revela
- **Nivel**: servicio
- **WHEN** el embedding nuevo coincide con la plantilla activa de otra cuenta
- **THEN** el usuario recibe una respuesta genérica, se crea un caso de revisión para el administrador y no se devuelve ningún identificador

#### Scenario: [BIO-015] Reenrolar revoca la plantilla anterior en la misma transacción
- **Nivel**: servicio
- **WHEN** se activa una plantilla nueva para un usuario con plantilla ACTIVA
- **THEN** la anterior pasa a REVOCADA en la misma transacción y solo existe una ACTIVA

### Requisito: Protección de plantillas
El sistema DEBE guardar solo embeddings cifrados con AES-256-GCM, IV aleatorio de 96 bits y AAD `usuario_ref‖version_modelo`.

#### Scenario: [BIO-016] AAD alterado impide descifrar
- **Nivel**: servicio
- **GIVEN** una plantilla cifrada para el usuario A
- **WHEN** se intenta descifrar con el AAD del usuario B
- **THEN** el descifrado falla y se registra el evento

#### Scenario: [BIO-017] No se comparan modelos distintos
- **Nivel**: servicio
- **WHEN** la plantilla tiene una `version_modelo` distinta de la actual
- **THEN** no se compara y se exige reenrolamiento

#### Scenario: [BIO-018] Revocar el consentimiento elimina la plantilla y el siguiente ingreso exige registrarse
- **Nivel**: aceptacion
- **GIVEN** un usuario con rostro registrado y una sesión `ACTIVA`
- **WHEN** revoca su consentimiento en «Mi cuenta»
- **THEN** la plantilla se elimina físicamente de `bio-db`, queda auditoría y la sesión termina (la siguiente petición recibe 401)
- **AND** en el siguiente ingreso, la contraseña responde `siguiente_factor: TOTP` y, tras un TOTP válido, `GET /bff/session` responde `estado: "PENDIENTE_ENROLAMIENTO"` hasta que acepte las condiciones y registre el rostro

### Requisito: Reto de enrolamiento con sesión autenticada con dos factores
El sistema DEBE emitir el reto de enrolamiento solo a una sesión con `amr` que incluya `pwd` y `otp` (estado `ACTIVA` o `PENDIENTE_ENROLAMIENTO`) y con consentimiento biométrico vigente. El reto DEBE tener las mismas garantías que el de login (nonce aleatorio de un solo uso, ≤ 60 s, solo `nonce_hash` en `bio-db`) y DEBE quedar marcado con su propósito, de modo que un nonce de enrolamiento no sirva para un login ni al revés.

#### Scenario: [BIO-019] Reto de enrolamiento con sesión ACTIVA pwd + otp
- **Nivel**: aceptacion
- **GIVEN** una sesión ACTIVA con `amr = ["pwd","otp"]`, `X-CSRF-Token` válido y consentimiento biométrico vigente
- **WHEN** solicita `POST /bff/auth/face/enroll/challenge`
- **THEN** recibe 201 con `{challenge_id, nonce, instruccion, expira_en}` y `expira_en` ≤ 60 s
- **AND** en `bio-db` existe un `reto_liveness` con `proposito = ENROLAMIENTO`, ligado al usuario y a su `sesion_ref`, que guarda `nonce_hash` y no el nonce

#### Scenario: [BIO-020] Reto de enrolamiento sin pwd + otp se rechaza
- **Nivel**: servicio
- **WHEN** se solicita `POST /bff/auth/face/enroll/challenge` sin cookie, con solo `__Host-presid`, o con una sesión ACTIVA con `amr = ["pwd","face"]`
- **THEN** responde 401 (sin sesión o con presesión) o 403 (sesión con otro `amr`), con cuerpo genérico
- **AND** no se crea ningún `reto_liveness` en `bio-db`

#### Scenario: [BIO-021] Sin consentimiento vigente no se emite reto de enrolamiento
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA con `amr = ["pwd","otp"]` de un usuario que nunca otorgó el consentimiento biométrico, o que lo revocó (`revocado_en` no nulo)
- **WHEN** `auth-svc` recibe `POST /face/enroll/challenge`
- **THEN** responde 403 con cuerpo genérico y no llama a `bio-svc`
- **AND** el `bff` devuelve al navegador 403 genérico

#### Scenario: [BIO-022] Un nonce no sirve para otro propósito
- **Nivel**: servicio
- **GIVEN** un reto vigente con `proposito = ENROLAMIENTO` y otro con `proposito = LOGIN`
- **WHEN** el nonce de enrolamiento se envía a `/bff/auth/face/verify`, o el de login a `/bff/auth/face/enroll`
- **THEN** `bio-svc` lo rechaza con 409 genérico y registra `NONCE_INVALIDO`, igual que [BIO-002]
- **AND** ninguno de los dos nonces queda marcado como consumido por la petición rechazada, y no se crea ni modifica ninguna plantilla

#### Scenario: [BIO-023] El reto de enrolamiento se acepta en PENDIENTE_ENROLAMIENTO
- **Nivel**: servicio
- **GIVEN** una sesión en estado `PENDIENTE_ENROLAMIENTO` con `amr = ["pwd","otp"]`, `X-CSRF-Token` válido y consentimiento biométrico vigente
- **WHEN** solicita `POST /bff/auth/face/enroll/challenge`
- **THEN** recibe 201 con `{challenge_id, nonce, instruccion, expira_en}`, igual que en [BIO-019]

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
