# plataforma — Delta del cambio `sin-plan-b-nube`

Fuente: ADR-0013 (sin plan B en la nube), decisión D9, diagramas 5 y 10.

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
