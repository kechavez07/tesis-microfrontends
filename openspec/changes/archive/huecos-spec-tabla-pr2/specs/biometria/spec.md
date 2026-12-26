# biometria — Delta del cambio `huecos-spec-tabla-pr2`

Fuente: issue #36 (hueco b), decisiones D9, D10 y D11, diagrama 7 (paso 4, solicitud de reto) y diagrama 6 (`reto_liveness`). Contratos: `contracts/openapi/bff-auth.yaml` (`POST /bff/auth/face/enroll/challenge`), `contracts/openapi/auth-svc.yaml` (`POST /face/enroll/challenge`) y `contracts/openapi/auth-bio.yaml` (`POST /retos` con `proposito`).

Complementa [BIO-001] (reto de login, solo en `PENDIENTE_ROSTRO`) y [BIO-012] (enrolar exige `pwd` + `otp`): hasta ahora ningún escenario permitía pedir el reto con el que se enrola.

## ADDED Requirements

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
