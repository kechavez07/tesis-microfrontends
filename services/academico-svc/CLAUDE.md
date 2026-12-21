# academico-svc — servicio GraphQL académico

**Stack:** Java 21 + Spring Boot 4.2 + Spring for GraphQL + Spring Security OAuth2 Resource Server + Spring Data JPA + Flyway + PostgreSQL (`academico-db`).
**Subagente:** `java-academico`. **Contratos:** `contracts/graphql/academico.graphql`, `contracts/token-interno/contrato.md` (`aud=academico-svc`).
**Redes:** `net-app`, `net-data-academico`.

## Reglas locales
- Resource Server con `jwk-set-uri` al JWKS del `bff`, `audiences: academico-svc`, validadores para `iss`, `typ=at+jwt` y solo ES256.
- Roles del claim `roles` mapeados a autoridades; `@PreAuthorize` en cada resolver y comprobación de propiedad (un estudiante solo ve sus matrículas y calificaciones).
- Introspección GraphQL y actuator sensibles desactivados en producción.

## Migraciones
Flyway en `src/main/resources/db/migration/`. La app arranca con `spring.flyway.enabled=false`; el perfil `migrate` activa Flyway, pone `spring.main.web-application-type=none` y termina al migrar (lo usa `academico-migrate`).

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DATABASE_URL=… t make ci`.

Ciclo TDD rápido (local): `./mvnw spring-boot:run` y luego `./mvnw test`.

## Configuración de base de datos
Lee `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` y la contraseña **solo** de `DB_PASSWORD_FILE`. Mientras el CI entregue `DB_PASSWORD`, `make` la pasa a un fichero temporal. Lo mismo para la app y para su migración (`<svc>-migrate`). Nunca un valor por defecto.

## Tests obligatorios
Los nueve casos de `contracts/token-interno/contrato.md` · un estudiante no accede a calificaciones de otro.
