# Tareas: huecos de especificación de la tabla del PR 2

| # | Tarea | Área | Rol | Escenarios | Depende de | Estado |
|---|---|---|---|---|---|---|
| 1 | Pruebas pendientes (`test.fixme`) de los escenarios de aceptación nuevos | `tests/acceptance` | `qa-aceptacion` | SES-011, BIO-019 | — | Pendiente (PR de `qa-aceptacion`; dependencia de merge del PR de la issue #143) |
| 2 | Logout en el `bff`: CSRF, borrado en Redis, expiración de la cookie, llamada a la revocación sin depender de su éxito | `services/bff` | `node-backend` | SES-011, SES-012, SES-013, SES-014 | 4 (o un doble de `auth-svc` según `auth-svc.yaml`) | En curso (#64, PR #142) |
| 3 | `sesion_ref` en `presess:*`/`sess:*`, `GET /perfil` al activar, `sub=bff` solo en `POST /password`, `X-Token-Bio` en `/face/*`, `presesion_terminada` en TOTP | `services/bff` | `node-backend` | AUT-011, TOK-016 | — (parte de #64) | En curso (#64, PR #142) |
| 4 | `auth-svc`: fila `sesion` en `POST /password`, `POST /sesiones/{sesion_ref}/revocacion` idempotente y con control de propiedad, `GET /perfil` | `services/auth-svc` | `auth-python` | SES-012 | — | En curso: fila `sesion` en `POST /password` hecha (PR #132); revocación y `GET /perfil` pendientes (#65) |
| 5 | `auth-svc`: límite de TOTP por presesión y `fallos_totp` por cuenta con bloqueo de 15 min; TOTP aceptado en `PENDIENTE_ROSTRO` | `services/auth-svc` | `auth-python` | AUT-011, AUT-012 | 4; bloqueo de cuenta de #82 | Pendiente (#65) |
| 6 | `auth-svc`: `sub=bff` solo en `/password`; reto de enrolamiento con control de `amr` y consentimiento | `services/auth-svc` | `auth-python` | TOK-016, BIO-020, BIO-021 | 4 | En curso: `sub=bff` aceptado en `/password` (PR #132, la prueba cita TOK-016 sin corchetes); reto de enrolamiento pendiente |
| 7 | `bio-svc`: `reto_liveness.proposito` (migración de expansión), `POST /retos` con propósito, consumo filtrado por propósito en `/verificaciones` y `/enrolamientos` | `services/bio-svc` | `biometria` | BIO-019, BIO-022 | — (fase 6B) | Pendiente (#68) |
| 8 | Ruta `POST /bff/auth/face/enroll/challenge` en el `bff`, que acepta `ACTIVA` y `PENDIENTE_ENROLAMIENTO` con `amr` `pwd` + `otp` | `services/bff` | `node-backend` | BIO-019, BIO-020, BIO-023 | 6 (o doble) | Pendiente |
| 9 | `admin-svc`, `academico-svc` y `biblioteca-svc` rechazan `sub=bff` (una prueba por servicio) | `services/*-svc` | `node-backend`, `java-academico`, `php-biblioteca` | TOK-016 | — | Pendiente |
| 10 | Actualizar diagramas 3, 4 (04b), 5, 6, 7/7a y 8 según `design.md` («Diagramas afectados»), y cambiar los «pendiente: #36» del md por enlaces a este cambio | `docs/arquitectura` | `arquitecto` | — | Fusión de este cambio | Pendiente |
| 11 | Mover los deltas a `openspec/specs/` y archivar el cambio **antes** de las tareas de implementación, para que sus pruebas citen los IDs entre corchetes: `scripts/trazabilidad.py` solo lee `openspec/specs/` y rechaza un `[ID]` que no esté allí. Los escenarios de servicio quedan SIN TEST hasta que se cierre su tarea | `openspec/` | `arquitecto` | Todos | 1 | Hecho en el PR de la issue #143 |

Corrección al archivar (issue #143): la tarea 11 decía «Al cerrar #64, #69 y la fase 6B» y dependía de 2–9. Esperar a la implementación bloqueaba esa misma implementación, porque sus pruebas no podían citar `[TOK-016]` ni `[AUT-011]`.
