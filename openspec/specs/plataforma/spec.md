# plataforma — Especificación

## Propósito
Despliegue en Docker Compose con un único punto de entrada, redes internas por zona de confianza, secretos fuera del código y cabeceras de seguridad en el borde. Fuente: diagramas 2 y 10, decisiones D6 y D12. Corrige los hallazgos #5, #11 y #16 de LoginSWS.

## Requisitos

### Requisito: Único punto de entrada
Solo `edge-proxy` DEBE publicar puertos (443, y 80 solo para redirigir).

#### Scenario: [PLT-001] Solo el proxy publica puertos
- **Nivel**: servicio
- **WHEN** se ejecuta `docker compose config`
- **THEN** el único servicio con `published` es `edge-proxy`

#### Scenario: [PLT-002] HTTP redirige a HTTPS con HSTS
- **Nivel**: aceptacion
- **WHEN** se accede por `http://`
- **THEN** responde una redirección a `https://` y las respuestas HTTPS incluyen `Strict-Transport-Security`

### Requisito: Segmentación de red
Las redes `net-app`, `net-bio` y cada `net-data-<servicio>` DEBEN ser internas; cada base de datos solo comparte red con su servicio dueño, y `bio-svc` solo debe ser alcanzable desde `auth-svc`.

#### Scenario: [PLT-003] Redes internas declaradas
- **Nivel**: servicio
- **THEN** `net-app`, `net-bio` y todas las `net-data-*` tienen `internal: true` en `docker compose config`
- **AND** ninguna base de datos comparte red con un servicio que no sea su dueño

#### Scenario: [PLT-004] bio-svc aislado
- **Nivel**: servicio
- **THEN** `bio-svc` y `bio-db` solo pertenecen a `net-bio`, y los únicos otros miembros de `net-bio` son `auth-svc` y `bio-migrate`

#### Scenario: [PLT-005] Endpoints internos bloqueados en el borde
- **Nivel**: aceptacion
- **WHEN** se solicita `/internal/jwks.json` desde fuera
- **THEN** el `edge-proxy` responde 404 o 403

### Requisito: Secretos
Los secretos DEBEN entregarse como Docker secrets, y cada servicio DEBE negarse a arrancar si falta uno.

#### Scenario: [PLT-006] Arranque falla sin secreto
- **Nivel**: servicio
- **WHEN** un servicio arranca sin su archivo en `/run/secrets/`
- **THEN** termina con error explícito y no usa valores por defecto

#### Scenario: [PLT-007] Ningún secreto en environment
- **Nivel**: servicio
- **THEN** `docker compose config` no contiene contraseñas ni claves en `environment:`

### Requisito: Cabeceras y superficie expuesta
El borde DEBE añadir las cabeceras de seguridad, y producción NO DEBE exponer Swagger, introspección GraphQL ni modo debug.

#### Scenario: [PLT-008] Cabeceras de seguridad presentes
- **Nivel**: aceptacion
- **THEN** las respuestas incluyen CSP, `X-Content-Type-Options: nosniff`, `Referrer-Policy` y `frame-ancestors 'none'`

#### Scenario: [PLT-009] Introspección y Swagger deshabilitados
- **Nivel**: aceptacion
- **WHEN** se envía una consulta `__schema` a cualquier `/graphql/<módulo>` o se pide `/docs` u `/openapi.json`
- **THEN** la introspección se rechaza y las rutas de documentación devuelven 404

#### Scenario: [PLT-010] Logs sin datos sensibles
- **Nivel**: servicio
- **WHEN** se ejecuta un login completo con rostro
- **THEN** ningún log contiene la contraseña, cookies, tokens, nonces, imágenes ni embeddings, y todos llevan `correlation_id`

### Requisito: Excepción de desarrollo
Además de `edge-proxy`, solo `docker-compose.dev.yml` PUEDE publicar puertos, y DEBE limitarse a los de las `*-db` y a `127.0.0.1`; es solo para depurar y nunca se usa en ninguna medición (ADR-0014). Los compose base, ci y prod siguen bajo `PLT-001`.

#### Scenario: [PLT-011] Excepción de desarrollo
- **Nivel**: servicio
- **GIVEN** `infra/compose/docker-compose.dev.yml` aplicado sobre `infra/compose/docker-compose.yml`
- **WHEN** se ejecuta `docker compose -f docker-compose.yml -f docker-compose.dev.yml config`
- **THEN** los únicos servicios con `published` son `edge-proxy` y las `*-db`
- **AND** cada puerto publicado por una `*-db` tiene `host_ip: 127.0.0.1`
- **AND** el compose base y sus combinaciones con `docker-compose.ci.yml` y `docker-compose.prod.yml` siguen cumpliendo `PLT-001`
