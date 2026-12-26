# autorizacion-interna — Delta del cambio `huecos-spec-tabla-pr2`

Fuente: decisión D5, `contracts/token-interno/contrato.md` (claim `sub`, modificado en este cambio), RFC 9068 §2.2 y `contracts/openapi/auth-svc.yaml` (`POST /password`).

El contrato del token interno exigía `sub` = UUID del usuario en toda llamada, pero en la llamada de contraseña el usuario aún no está identificado. Como en RFC 9068 para las llamadas hechas por el propio cliente, en esa única llamada `sub` es el identificador del cliente: `bff`.

## ADDED Requirements

### Requisito: `sub=bff` solo en la llamada de contraseña
El `bff` DEBE emitir `sub=bff`, `roles = []` y sin `amr` solo en la llamada a `POST /password` de `auth-svc`. `auth-svc` DEBE aceptar `sub=bff` únicamente en ese endpoint, y todo consumidor DEBE rechazar con 401 un token con `sub=bff` en cualquier otro endpoint.

#### Scenario: [TOK-016] Un token con sub=bff solo abre el endpoint de contraseña
- **Nivel**: servicio
- **GIVEN** un token interno válido en firma, `alg`, `typ`, `iss`, `aud` y `exp`, con `sub = "bff"` y `roles = []`
- **WHEN** se presenta en `POST /password` de `auth-svc`
- **THEN** `auth-svc` lo acepta y procesa la credencial
- **AND** cuando el mismo tipo de token (con su `aud` correspondiente) se presenta en `POST /totp`, `POST /face/challenge`, `POST /sesiones/{sesion_ref}/revocacion` o `GET /perfil` de `auth-svc`, o en `/graphql` de `admin-svc`, `academico-svc` o `biblioteca-svc`, el servicio responde 401 sin procesar la petición
