# autorizacion-interna — Especificación

## Propósito
Propagación de identidad del BFF a los servicios con tokens internos de vida corta y audiencia única, validados por cada servicio con fallo cerrado. Fuente: diagrama 4, decisiones D5 y D7, `contracts/token-interno/contrato.md`. Corrige los hallazgos #8 y #14 de LoginSWS.

## Requisitos

### Requisito: Token interno por servicio
El `bff` DEBE emitir por cada llamada un JWT ES256 con `typ=at+jwt`, `aud` único del destino y vida ≤ 300 s, y NO DEBE reenviar la cookie ni un token del usuario.

#### Scenario: [TOK-001] Cada servicio recibe su propia audiencia
- **Nivel**: servicio
- **WHEN** el `bff` reenvía una operación de `/graphql/biblioteca` a `biblioteca-svc` y otra de `/graphql/academico` a `academico-svc`
- **AND** reenvía una segunda operación de `/graphql/academico` a `academico-svc`
- **THEN** cada servicio recibe un token distinto con `aud` igual a su nombre, y `aud` es una cadena, no un arreglo
- **AND** los dos tokens recibidos por `academico-svc` tienen `jti` distintos

#### Scenario: [TOK-002] Vida máxima de 300 segundos
- **Nivel**: servicio
- **THEN** todo token emitido cumple `exp - iat ≤ 300` y tiene `jti` único

### Requisito: Validación estricta en cada servicio
Cada servicio DEBE rechazar con 401 cualquier token que falle firma, `alg`, `iss`, `aud`, `typ` o `exp`. Este requisito se verifica en cada uno de los cinco servicios consumidores.

#### Scenario: [TOK-003] Audiencia de otro servicio se rechaza
- **Nivel**: servicio
- **WHEN** un servicio recibe un token válido con `aud` de otro servicio
- **THEN** responde 401

#### Scenario: [TOK-004] Algoritmo none o HS256 se rechaza
- **Nivel**: servicio
- **WHEN** recibe un token con `alg=none`, o con `HS256` firmado usando la clave pública como secreto
- **THEN** responde 401

#### Scenario: [TOK-005] Token expirado se rechaza
- **Nivel**: servicio
- **WHEN** `exp` está en el pasado más allá de la tolerancia de 30 s
- **THEN** responde 401

#### Scenario: [TOK-006] kid desconocido refresca el JWKS una vez
- **Nivel**: servicio
- **WHEN** llega un `kid` que no está en caché
- **THEN** el servicio descarga el JWKS una vez; si sigue sin existir, responde 401

#### Scenario: [TOK-007] Identidad por cabeceras se ignora
- **Nivel**: servicio
- **WHEN** una petición trae `X-User-Id` o similar sin token válido
- **THEN** responde 401

### Requisito: Autorización por rol y propiedad
Cada servicio DEBE autorizar por rol y comprobar la propiedad del recurso.

#### Scenario: [TOK-008] Mis préstamos solo devuelve los del usuario
- **Nivel**: aceptacion
- **GIVEN** dos estudiantes con préstamos
- **WHEN** el estudiante A consulta `MisPrestamos`
- **THEN** solo recibe sus préstamos

#### Scenario: [TOK-009] Acceso al recurso de otro usuario se rechaza (IDOR)
- **Nivel**: servicio
- **WHEN** el estudiante A pide por ID un préstamo o una calificación del estudiante B
- **THEN** recibe `FORBIDDEN` y se registra en auditoría

#### Scenario: [TOK-010] Rol insuficiente devuelve FORBIDDEN
- **Nivel**: aceptacion
- **WHEN** un ESTUDIANTE ejecuta una operación de `admin-svc`
- **THEN** recibe un error GraphQL `FORBIDDEN` sin detalle interno

#### Scenario: [TOK-011] Token rechazado por un servicio GraphQL de dominio no se reintenta
- **Nivel**: servicio
- **WHEN** un servicio GraphQL de dominio devuelve 401 interno
- **THEN** el `bff` responde un error genérico, registra el evento y no reintenta con otra audiencia
