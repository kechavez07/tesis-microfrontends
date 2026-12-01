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
- **WHEN** envía `multipart/form-data` a `/bff/auth/face/verify` con fotogramas que superan PAD, gesto y similitud ≥ τ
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
El sistema DEBE exigir autenticación previa con `pwd` + `otp` (o un token de enrolamiento de un solo uso) y consentimiento explícito antes de capturar.

#### Scenario: [BIO-012] Enrolamiento sin autenticación se rechaza
- **Nivel**: aceptacion
- **WHEN** se llama a `/bff/auth/face/enroll` sin sesión ACTIVA con `amr` que incluya `pwd` y `otp`
- **THEN** responde 401 o 403 y no se crea plantilla

#### Scenario: [BIO-013] Sin consentimiento no hay captura
- **Nivel**: aceptacion
- **GIVEN** un usuario que no aceptó el consentimiento vigente
- **WHEN** abre el enrolamiento
- **THEN** `mf-sso` no solicita la cámara y ofrece continuar con TOTP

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

#### Scenario: [BIO-018] Revocar el consentimiento elimina la plantilla
- **Nivel**: aceptacion
- **WHEN** el usuario revoca su consentimiento
- **THEN** la plantilla se elimina físicamente, el factor pasa a TOTP y queda auditoría
