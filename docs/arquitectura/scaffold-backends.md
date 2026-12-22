# Definición del scaffold de backends (fase 6B)

- **Estado:** vigente en el repositorio desde el 5-dic (issue #60, PR #80) y aplicado: los seis servicios ya tienen su andamio en `develop` (`auth-svc` #132, `bff` #133, `bio-svc` #136, `admin-svc` #174, `academico-svc` #175, `biblioteca-svc` y `biblioteca-web` #183). Decisiones cerradas el 4-dic (§8). El resto del documento describe el repositorio en `8221e84`, antes de esos PR.
- **Fuente:** `develop` en `8221e84`: `infra/compose/docker-compose.yml`, los `Dockerfile`, `Makefile` y `CLAUDE.md` de cada servicio, y `CLAUDE.md` raíz (R1–R15).
- **Para qué sirve:** que los 6 agentes entreguen el mismo tipo de andamio y sepan cuándo han terminado. Es el equivalente de la tabla 1.4 de la fase 6A para los frontends.

## 1. Qué es y qué no es el scaffold

El scaffold deja cada servicio **arrancable, comprobable y seguro por defecto**, sin funcionalidad de negocio.

| Entra en el scaffold | No entra (va en las tareas con escenarios) |
|---|---|
| Proyecto del stack con versiones exactas y lockfile | Endpoints de negocio, resolvers y esquemas GraphQL |
| Carga de configuración con **fallo cerrado** (R12) | Validación del token interno (TOK-*) y autorización por rol (R4) |
| `GET /health` | Sesión, CSRF, login, TOTP, retos, PAD, ArcFace |
| Logs JSON con `correlation_id` (R11) | Pesos de modelos de `bio-svc` (issue #67, tras #61) |
| Herramienta de migraciones configurada, sin tablas de negocio (R13) | Tablas de dominio |
| Makefile y Dockerfile con sus objetivos funcionando | Contratos OpenAPI, SDL o Pact |
| Pruebas de arranque, configuración y salud (TDD) | Pruebas de aceptación |

El scaffold no implementa escenarios con ID; por eso no los cita (mismo criterio que la 6A). Sus pruebas citan la regla que cubren (R11, R12, R13…).

## 2. Ficha por servicio

Datos tomados del compose y de los Dockerfile actuales. Lo que no está fijado lo marca «(decide el agente)», con la condición de anotarlo en el PR.

| Servicio | Stack (versión exacta: decide el agente, última estable compatible) | Código en | Puerto interno | Salud | Redes | Secretos (Docker secrets, R12) | Migraciones | Rol |
|---|---|---|---|---|---|---|---|---|
| `bff` | Node 22.23.5, NestJS, TypeScript, `jose`, cliente Redis | `src/` | 3000 | `GET /health` | `net-edge`, `net-app` | `jwt_signing_key`, `auth_assertion_public_key`, `redis_password` | No tiene base | `node-backend` |
| `auth-svc` | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, `argon2-cffi`, `pyotp` | **`app/`** | 8000 | `GET /health` | `net-app`, `net-bio`, `net-data-auth`, `net-egress` | `auth_db_password`, `totp_key`, `smtp_password`, `auth_assertion_signing_key` | Alembic, `auth-migrate` | `auth-python` |
| `bio-svc` | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, `cryptography` | **`app/`** | 8000 | `GET /health` | solo `net-bio` | `bio_db_password`, `template_key`, `jwt_public_key` | Alembic, `bio-migrate` | `biometria` |
| `admin-svc` | Node 22.23.5, NestJS, GraphQL | `src/` | 3000 | `GET /health` | `net-app`, `net-data-admin` | `admin_db_password` | `node dist/migrate.js`, `admin-migrate` | `node-backend` |
| `academico-svc` | Java 21 (Temurin), Spring Boot con soporte abierto vigente en dic-2026 (no la 3.5, sin soporte desde el 30-06-2026; el agente lo verifica y lo anota en el PR), Spring for GraphQL, Spring Data JPA, Flyway, Maven Wrapper | `src/` | 8080 | `GET /actuator/health` (solo `health` expuesto) | `net-app`, `net-data-academico` | `academico_db_password` | Flyway, `academico-migrate` | `java-academico` |
| `biblioteca-svc` | PHP 8.3-fpm, Laravel con parches de seguridad vigentes en dic-2026 (no la 11; el agente lo verifica y lo anota en el PR), Lighthouse, Composer 2 | `app/` (Laravel) | 9000 (php-fpm) | ping de php-fpm (`/ping` → `pong`) | `net-app`, `net-data-biblioteca` | `biblioteca_db_password` | `php artisan migrate`, `biblioteca-migrate` | `php-biblioteca` |
| `biblioteca-web` | nginx (`Dockerfile.web`) delante de php-fpm | `docker/nginx.conf` | 8080 | la de su imagen | solo `net-app` (nginx no habla con PostgreSQL; mínimo privilegio, D6). Si el compose lo tiene también en `net-data-biblioteca`, `infra` lo quita | — | — | `php-biblioteca` (+ `infra` si toca el compose) |

Base de datos de cada servicio: PostgreSQL 16, base y usuario con el nombre del módulo (`auth`, `bio`, `admin`, `academico`, `biblioteca`), contraseña desde `DB_PASSWORD_FILE` (R10). `bff` usa Redis 7.4 (`session-store`).

## 3. Criterios comunes

### 3.1 Configuración con fallo cerrado (R12)
- Un único módulo de configuración por servicio, que se carga **antes** de abrir el puerto.
- Cada secreto se lee del archivo indicado por una variable `<NOMBRE>_FILE` (por ejemplo, `DB_PASSWORD_FILE`). Nunca de una variable con el valor en claro, salvo `DATABASE_URL`/`DB_PASSWORD` en el contenedor `test` del CI.
- Si falta la variable, el archivo no existe o está vacío, el proceso **termina con código distinto de 0** y un mensaje que nombra la variable, nunca el valor (R11).
- `DB_HOST`, `DB_PORT`, `DB_NAME` y `DB_USER` son obligatorios y **sin valor por defecto**.
- `bio-svc`: el umbral τ es configuración (no secreto), en `BIO_UMBRAL_TAU`; si falta, no es numérico o no está en (0, 1), el servicio no arranca (ADR-0013). Valor provisional (alcance funcional, 4-dic): el umbral por defecto de DeepFace para ArcFace con distancia coseno, **comprobado en la versión fijada** de DeepFace y anotado en el PR; la calibración con LFW llega después (#73).
- Prueba unitaria obligatoria: una por secreto y por variable obligatoria, que comprueba la salida con error. Es el **RED** del scaffold.

### 3.2 Salud
- `GET /health` (o el equivalente de la ficha) responde 200 con `{"status":"ok"}` y nada más: sin versiones, sin trazas, sin nombres de host.
- Comprueba lo que el servicio necesita para funcionar: conexión a su base (ping) o a Redis en el `bff`. Si falla, responde 503 con exactamente `{"status":"error"}` y nada más, sin detalles de la causa (R14).
- No exige token ni sesión. No es accesible desde fuera: el Caddyfile solo enruta `/bff/*` y `/graphql/*` hacia el `bff` (R5).
- `bio-svc`: en el scaffold, la salud **no** depende de los pesos de los modelos (ver §5.3).

### 3.3 Logs y errores
- Logs en JSON por la salida estándar, con `correlation_id` tomado de `X-Request-Id` o generado si falta (R11).
- Nunca contraseñas, cookies, tokens, TOTP, nonces, imágenes, embeddings ni el contenido de los secretos (R11).
- Errores al cliente genéricos, sin `str(e)` ni trazas (R14).
- Sin documentación interactiva: FastAPI con `docs_url=None, redoc_url=None, openapi_url=None`; NestJS sin Swagger; GraphQL sin introspección ni playground en producción (R15).

### 3.4 Contenedor
- Objetivos del Dockerfile que deben construir: `test` (ejecuta `make ci`) y `runtime`. `bio-svc` además tiene `models` y `runtime-ci` (§5.3).
- `runtime` corre como usuario no root y funciona con `read_only: true` del compose. Si el framework necesita escribir (por ejemplo, Tomcat en `academico-svc` o las vistas de Laravel), solo en `/tmp`, y el agente pide a `infra` el `tmpfs: [/tmp]` correspondiente en el compose.
- El `HEALTHCHECK` del Dockerfile apunta a la ruta de salud de la ficha y el contenedor llega a `healthy`.
- Sin descargas en tiempo de ejecución ni dependencias por CDN (R15). Versiones exactas en el lockfile (`package-lock.json`, `requirements.txt` con versiones fijadas, `pom.xml`, `composer.lock`).

### 3.5 Migraciones (R13)
- La herramienta queda configurada y `make migrate` (o el contenedor `<svc>-migrate`) termina con 0 sobre una base vacía.
- Sin tablas de negocio. Si la herramienta exige una migración inicial, vacía.
- La aplicación **nunca** migra al arrancar.

### 3.6 Makefile y pruebas
- Objetivos con estos nombres exactos (los llama el CI): `lint`, `test-unit`, `migrate`, `test-integration`, `test-contract`, `ci`.
- `test-unit`: pruebas reales de configuración (§3.1), salud y formato de logs.
- `test-integration`: en los servicios con base, al menos una prueba real que arranca la app contra la base del CI y comprueba `/health` = 200. En el `bff`, contra Redis.
- `test-contract`: hasta que existan los contratos y sus pruebas, el objetivo queda como `@true` con un comentario `# sin pruebas de contrato hasta <issue>`, igual que en la 6A. Nunca se desactiva una prueba que ya exista (inamovible del proceso).
- Linter y formateador del stack configurados y en verde.

### 3.7 Forma de trabajar
- TDD: el agente enseña el RED (la prueba de configuración fallando por el motivo correcto) antes de escribir código.
- Escribe solo con Write/Edit, dentro de su carpeta (`services/<svc>/`). Lo que toque el compose, el Caddyfile o el CI lo pide a `infra`.
- Un issue, un worktree y un PR por servicio. Título `feat(<svc>): crea el scaffold …`, cuerpo con `Sin escenario: scaffold de la fase 6B (docs/arquitectura/scaffold-backends.md)`.

## 4. Definición de terminado (por servicio)

- [ ] `make ci` en verde dentro de la imagen: `docker build --target test` y `docker run … make ci`.
- [ ] `docker build --target runtime` construye.
- [ ] Con secretos **ficticios** en un directorio temporal, el contenedor `runtime` llega a `healthy`.
- [ ] Sin uno de sus secretos o variables obligatorias, el contenedor termina con error y el log nombra la variable, no el valor.
- [ ] `<svc>-migrate` termina con 0 sobre una base vacía (servicios con base).
- [ ] `/health` responde exactamente `{"status":"ok"}`; 503 con exactamente `{"status":"error"}` si la base o Redis no responden.
- [ ] Ninguna ruta de documentación interactiva ni introspección.
- [ ] Logs en JSON con `correlation_id` y sin datos sensibles.
- [ ] `verificar_repo.sh` deja de marcar el servicio como «sin scaffold».
- [ ] El job `unidad (<svc>)` del CI en verde en el PR.
- [ ] `revisor-seguridad` revisado en `bff`, `auth-svc` y `bio-svc`.

## 5. Notas por servicio

### 5.1 `bff`
- Sin endpoints de autenticación todavía: solo `/health`. `/internal/jwks.json`, sesiones y CSRF llegan con #62 y #64.
- Carga y valida al arrancar la clave privada ES256 (`jwt_signing_key`) y la pública de la aserción (`auth_assertion_public_key`): si no son PEM válidos, no arranca.

### 5.2 `auth-svc`
- El Dockerfile copia `app/` y `alembic.ini`: el código va en `app/` (hoy hay un `src/.gitkeep` que sobra).
- `smtp_password` se lee y valida al arrancar aunque el envío de correo llegue después.

### 5.3 `bio-svc`
- El código va en `app/`, como dice el Dockerfile.
- **Los pesos de los modelos no forman parte del scaffold.** La etapa `models` (y `app/models_fetch.py`) se hace en #67, después de `licencias-modelos.md` (#61). El scaffold debe construir el objetivo `runtime` sin esa etapa o con `models/manifest.sha256` vacío, y su salud no depende de los modelos. Motivo: `auth-svc` tiene `depends_on: bio-svc: service_healthy`, así que el hito 1 (contraseña + TOTP) necesita a `bio-svc` arrancado aunque el rostro no esté listo.
- `runtime-ci` copia `tests/fakes/`. El scaffold crea la carpeta vacía con un `README` que explica para qué es; el comparador falso llega con las pruebas de aceptación (#72). Prueba obligatoria desde ya: la imagen `runtime` no contiene `app/fakes`.
- Ninguna escritura a disco en ningún caso (R8): una prueba lo comprueba sobre `/health`.

### 5.4 `admin-svc`
- El compose ejecuta la migración con `node dist/migrate.js`: el scaffold debe generar ese archivo en la compilación.

### 5.5 `academico-svc`
- Spring Boot con `management.endpoints.web.exposure.include=health` y sin detalles (`show-details=never`).
- Necesita `tmpfs: [/tmp]` en el compose (Tomcat): pedirlo a `infra`.

### 5.6 `biblioteca-svc` y `biblioteca-web`
- Crear `composer.json` y `composer.lock` resuelve el fallo de Dependabot (`composer.json not found`).
- Laravel sin sesiones ni caché en disco (el compose ya fija `SESSION_DRIVER=array`, `CACHE_STORE=array`, `LOG_CHANNEL=stderr`). Sin `.env` en el repo; `APP_KEY` no se usa o llega como secreto si hiciera falta (preguntar antes).

## 6. Inconsistencias del repo que el scaffold resuelve o escala

| Dónde | Problema | Quién |
|---|---|---|
| `auth-svc`, `bio-svc` | El Dockerfile usa `app/`; el repo tiene `src/` | El propio agente |
| Compose | `auth-svc` y `bio-svc` montan `totp_key`, `smtp_password` y `template_key`, pero no declaran `TOTP_KEY_FILE`, `SMTP_PASSWORD_FILE` ni `TEMPLATE_KEY_FILE` | `infra` (añadir las variables) |
| Compose | `bio-svc` no declara `BIO_UMBRAL_TAU` | `infra` + usuario (valor) |
| Compose | `academico-svc` sin `tmpfs` | `infra` |
| Compose | `biblioteca-web` en `net-data-biblioteca` (si lo está) | `infra` (dejarlo solo en `net-app`) |
| `bio-svc` | El issue #67 mezcla el scaffold con los modelos | Coordinador: dividirlo (scaffold sin modelos el lunes 7; modelos tras #61) |
| `bio-svc` | `models/manifest.sha256` vacío y `tests/fakes/` inexistente | #67 y #72 |
| `auth-svc` ↔ `bio-svc` | `depends_on: service_healthy`: el hito 1 necesita el scaffold de `bio-svc` | Calendario (ver §7) |

## 7. Orden recomendado

1. `bff`, `auth-svc` y `bio-svc` (scaffold sin modelos) el lunes 7, en paralelo. El de `bio-svc` es corto y desbloquea el hito 1.
2. Un PR de `infra` con las variables `*_FILE`, `BIO_UMBRAL_TAU` y el `tmpfs` de `academico-svc`, en paralelo o justo después.
3. `admin-svc`, `academico-svc` y `biblioteca-svc`, después de la demo del 15 de diciembre.

## 8. Decisiones cerradas (4-dic)

1. **Secretos:** todos los servicios leen `<NOMBRE>_FILE` (como ya hacen la base de datos y el `bff`). `infra` añade al compose las variables que faltan (§6).
2. **`bio-svc`:** su scaffold, sin modelos, va el lunes 7 junto a `bff` y `auth-svc`, porque `auth-svc` depende de que esté sano. Los modelos van en #67, después de las licencias (#61).
3. **τ provisional:** el umbral por defecto de DeepFace para ArcFace con coseno, comprobado en la versión fijada (alcance funcional). Se calibra con LFW después (#73).

## 9. Relación con el alcance funcional (`docs/arquitectura/alcance-funcional.md`)

El scaffold no implementa nada del alcance, pero los agentes deben saber qué viene después para no cerrarse puertas:
- `bio-svc` incorporará MediaPipe en Python (Face Detector, Face Landmarker y Object Detector con EfficientDet-Lite) antes de Silent-Face y ArcFace (#68). Sus pesos irán en la etapa `models` con hash, como los demás, tras #61.
- `auth-svc` tendrá bloqueo por contraseña (5 fallos → 15 min) y el flujo de primer ingreso (cambio de contraseña, TOTP, condiciones y rostro): escenarios del cambio SDD `openspec/changes/archive/primer-ingreso-y-enrolamiento/` (#82), ya en `openspec/specs/`.
- `mf-sso` va por ruta (zona externa); no afecta a los backends.
