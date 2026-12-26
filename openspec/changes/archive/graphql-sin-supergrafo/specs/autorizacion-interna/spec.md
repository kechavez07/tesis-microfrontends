# autorizacion-interna — Delta del cambio `graphql-sin-supergrafo`

Fuente: ADR-0011, decisiones D2, D5 y D7, diagramas 4 y 5 (flujo F14).

## ADDED Requirements

### Requisito: Enrutamiento GraphQL por módulo en el `bff`
El `bff` DEBE exponer solo `POST /graphql/admin`, `POST /graphql/academico` y `POST /graphql/biblioteca`; DEBE validar cada operación contra `contracts/graphql/<módulo>.graphql` antes de emitir el token interno, y DEBE reenviar al servicio solo `query`, `variables` y `operationName` con las cabeceras de una lista blanca: `Authorization: Bearer` emitido por el `bff`, `X-Request-Id` y `Content-Type`; cualquier otra cabecera del navegador se descarta.

#### Scenario: [TOK-012] Módulo desconocido devuelve 404 sin emitir token
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA con cookie y `X-CSRF-Token` válidos
- **WHEN** llega `POST /graphql/inexistente` con una operación bien formada
- **THEN** el `bff` responde 404 con cuerpo genérico
- **AND** no emite ningún token interno ni hace ninguna llamada a `admin-svc`, `academico-svc` ni `biblioteca-svc`

#### Scenario: [TOK-013] Operación que no valida contra el SDL del módulo no llega al servicio
- **Nivel**: servicio
- **GIVEN** una sesión ACTIVA con cookie y `X-CSRF-Token` válidos
- **WHEN** llega a `POST /graphql/biblioteca` una operación que pide un campo inexistente en `contracts/graphql/biblioteca.graphql` (por ejemplo, un campo de `academico-svc`)
- **THEN** el `bff` responde un error GraphQL de validación genérico, sin eco del esquema ni sugerencias de campos
- **AND** no emite token interno ni hace ninguna llamada a `biblioteca-svc`

#### Scenario: [TOK-014] Introspección rechazada en producción en cada módulo
- **Nivel**: servicio
- **GIVEN** el `bff` arrancado en modo producción y una sesión ACTIVA válida
- **WHEN** llega a `POST /graphql/admin`, `/graphql/academico` o `/graphql/biblioteca` una operación con `__schema` o `__type`
- **THEN** el `bff` la rechaza con un error GraphQL genérico
- **AND** no hace ninguna llamada al servicio de ese módulo

#### Scenario: [TOK-015] La petición reenviada no lleva credenciales del navegador
- **Nivel**: servicio
- **GIVEN** una petición válida a `POST /graphql/academico` con cookie `__Host-sid` y `X-CSRF-Token`
- **AND** el navegador añade además `Authorization: Bearer <token-del-navegador>` y `X-User-Id: <uuid-ajeno>`
- **WHEN** el `bff` la reenvía a `academico-svc`
- **THEN** la petición recibida por `academico-svc` lleva solo cabeceras de la lista blanca: `Authorization` emitido por el `bff`, `X-Request-Id` y `Content-Type`
- **AND** su `Authorization` es un token emitido por el `bff` con `aud=academico-svc`, distinto del `Authorization` enviado por el navegador
- **AND** no contiene `X-User-Id`, `Cookie` ni `X-CSRF-Token`
- **AND** su cuerpo lleva solo `query`, `variables` y `operationName`

## MODIFIED Requirements

### Requisito: Token interno por servicio
(Sin cambios en el texto del requisito.)

#### Scenario: [TOK-001] Cada servicio recibe su propia audiencia
- **Nivel**: servicio
- **WHEN** el `bff` reenvía una operación de `/graphql/biblioteca` a `biblioteca-svc` y otra de `/graphql/academico` a `academico-svc`
- **AND** reenvía una segunda operación de `/graphql/academico` a `academico-svc`
- **THEN** cada servicio recibe un token distinto con `aud` igual a su nombre, y `aud` es una cadena, no un arreglo
- **AND** los dos tokens recibidos por `academico-svc` tienen `jti` distintos

### Requisito: Autorización por rol y propiedad
(Sin cambios en el texto del requisito.)

#### Scenario: [TOK-011] Token rechazado por un servicio GraphQL de dominio no se reintenta
- **Nivel**: servicio
- **WHEN** un servicio GraphQL de dominio devuelve 401 interno
- **THEN** el `bff` responde un error genérico, registra el evento y no reintenta con otra audiencia
