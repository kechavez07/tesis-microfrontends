# autorizacion-interna — Delta del cambio `pipeline-biometrico`

Fuente: comentario del 7 de diciembre en #83, ADR-0019, R4.

## MODIFIED Requirements

### Requisito: Token de supresión limitado a borrar la plantilla de su sujeto
(Sin cambios en el texto del requisito.)

#### Scenario: [TOK-018] El token de supresión solo borra la plantilla de su sujeto, una vez
- **Nivel**: servicio
- **GIVEN** un token válido con `typ=supresion+jwt`, `iss=auth-svc`, `aud=bio-svc`, `sub=U`, `creadas_antes=T` y `exp - iat = 60`, firmado con la clave de supresión, y una plantilla de U en `bio-db` con `creada_en < T`
- **WHEN** se envía a `DELETE /plantillas/U?creadas_antes=T` de `bio-svc`
- **THEN** responde 204, `bio-db` no tiene plantillas de U y el `jti` queda en `jti_supresion`
- **AND** repetir la misma petición con el mismo token responde 401
- **AND** responden 401 sin cambiar `bio-db`: el mismo tipo de token con `sub=U` en `DELETE /plantillas/V?creadas_antes=T`, en `POST /retos`, `POST /verificaciones` o `POST /enrolamientos`; uno sin el claim `creadas_antes`; uno con `exp - iat = 61`; uno con `typ=at+jwt` o `iss=bff` firmado con la clave de supresión; uno con `typ=supresion+jwt` firmado con la clave del `bff` o con la de la aserción; y uno con `alg=none`
