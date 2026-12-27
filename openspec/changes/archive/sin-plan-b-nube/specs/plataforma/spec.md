# plataforma — Delta del cambio `sin-plan-b-nube`

Fuente: ADR-0013 (sin plan B en la nube), decisión D9, diagramas 5 y 10; ADR-0014 (punto 5 de su Decisión) para la excepción de desarrollo.

## MODIFIED Requirements

### Requisito: Segmentación de red
Las redes `net-app`, `net-bio` y cada `net-data-<servicio>` DEBEN ser internas; cada base de datos solo comparte red con su servicio dueño, y `bio-svc` solo debe ser alcanzable desde `auth-svc`.

#### Scenario: [PLT-003] Redes internas declaradas
- **Nivel**: servicio
- **THEN** `net-app`, `net-bio` y todas las `net-data-*` tienen `internal: true` en `docker compose config`
- **AND** ninguna base de datos comparte red con un servicio que no sea su dueño

#### Scenario: [PLT-004] bio-svc aislado
- **Nivel**: servicio
- **THEN** `bio-svc` y `bio-db` solo pertenecen a `net-bio`, y los únicos otros miembros de `net-bio` son `auth-svc` y `bio-migrate`

## ADDED Requirements

### Requisito: Excepción de desarrollo
Además de `edge-proxy`, solo `docker-compose.dev.yml` PUEDE publicar puertos, y DEBE limitarse a los de las `*-db` y a `127.0.0.1`; es solo para depurar y nunca se usa en ninguna medición (ADR-0014). Los compose base, ci y prod siguen bajo `PLT-001`.

#### Scenario: [PLT-011] Excepción de desarrollo
- **Nivel**: servicio
- **GIVEN** `infra/compose/docker-compose.dev.yml` aplicado sobre `infra/compose/docker-compose.yml`
- **WHEN** se ejecuta `docker compose -f docker-compose.yml -f docker-compose.dev.yml config`
- **THEN** los únicos servicios con `published` son `edge-proxy` y las `*-db`
- **AND** cada puerto publicado por una `*-db` tiene `host_ip: 127.0.0.1`
- **AND** el compose base y sus combinaciones con `docker-compose.ci.yml` y `docker-compose.prod.yml` siguen cumpliendo `PLT-001`
