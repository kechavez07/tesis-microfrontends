# biometria — Delta del cambio `ajustes-version-1`

Fuente: issue #357, decisión del 2026-12-25 en #68, ADR-0017.

## MODIFIED Requirements

### Requisito: Controles de la captura en orden
El control 3 pasa de «sin mascarilla ni gafas de sol (los lentes de receta se permiten)» a «cara con landmarks (la versión 1 no detecta mascarilla ni gafas de sol, ADR-0017)». Su identificador `no_occlusion` y su `motivo` `FALLO_CALIDAD` no cambian. El resto del requisito queda igual.

#### Scenario: [BIO-032] Una cara sin landmarks se rechaza
- **Nivel**: servicio
- **GIVEN** un reto `LOGIN` vigente y unos fotogramas con una sola cara, sin celular, donde en alguno no se obtienen landmarks de la cara
- **WHEN** `auth-svc` llama a `POST /verificaciones`
- **THEN** responde 200 `{pad_ok: false, reto_ok: false, match: false, puntaje: null}`
- **AND** no se ejecutan los controles 4 a 6 y el nonce queda consumido
