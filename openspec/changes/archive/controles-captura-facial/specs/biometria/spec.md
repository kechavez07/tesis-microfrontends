# biometria — Delta del cambio `controles-captura-facial`

Fuente: issue #193, ADR-0024, `docs/arquitectura/alcance-funcional.md` (controles de la captura facial), decisiones D9, D10, D11, R14. Contratos: `contracts/openapi/auth-bio.yaml` 0.3.0 (`POST /verificaciones`, `POST /enrolamientos`), `contracts/openapi/auth-svc.yaml` y `contracts/openapi/bff-auth.yaml` (`face/verify`).

## ADDED Requirements

### Requisito: Controles de la captura en orden
`bio-svc` DEBE ejecutar sobre los fotogramas, en este orden y deteniéndose en el primer fallo: (1) exactamente una cara, (2) sin celular, (3) sin mascarilla ni gafas de sol (los lentes de receta se permiten), (4) gesto del reto, (5) PAD y (6) ArcFace. Un control fallido es una decisión, no un error: en el login responde 200 con `DecisionVerificacion`, donde todo control fallido o no ejecutado vale `false` y `puntaje` es `null` si ArcFace no se ejecutó. `auth-svc` lo cuenta como fallo facial y el navegador no sabe qué control falló.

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
