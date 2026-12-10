# Diseño: módulos de negocio

Las decisiones, alternativas y consecuencias están en ADR-0020, ADR-0021 y ADR-0022. Este diseño fija lo que cada pieza tiene que hacer.

## Servicios afectados

| Pieza | Qué cambia |
|---|---|
| `academico-svc` | Esquema de `contracts/graphql/academico.graphql`. Tablas `materia`, `asignacion_semestre`, `calificacion` (diagrama 6). Autoriza por rol del token y por `asignacion_semestre` de `sub`; el perfil de la asignación debe coincidir con el rol. Semillas de materias, asignaciones y notas. |
| `biblioteca-svc` | Esquema de `contracts/graphql/biblioteca.graphql`. Tablas `libro` y `reserva`. Reservar en una transacción que bloquea la fila del libro (`SELECT … FOR UPDATE`) y cuenta las reservas activas del libro y del usuario. Semillas desde `docs/datos/libros.json`. |
| `admin-svc` | Esquema de `contracts/graphql/admin.graphql`. Sin tablas de usuarios. Cliente de `POST /internal/token/intercambio` y de `POST /internal/sesiones/revocacion` del `bff`, y de `/admin/usuarios*` de `auth-svc`. |
| `auth-svc` | `/admin/usuarios*` (listar, crear con contraseña temporal, cambiar rol, desactivar) exigiendo `ADMIN` y `act.sub = admin-svc`; un usuario `SUSPENDIDO` falla en `POST /password` con el error genérico. Semillas de usuarios de prueba. Retirar `BIBLIOTECARIO` (migración hacia adelante, R13). |
| `bff` | Endpoints internos de intercambio y revocación (contrato del token interno). `sid` obligatorio en tokens `aud=admin-svc`. Empaqueta los tres SDL (TOK-013). Retirar `BIBLIOTECARIO` de `ROLES` y `Role`. |
| `mf-academico`, `mf-biblioteca`, `mf-admin` | Pantallas de los escenarios de aceptación. `mf-admin` llama a `crearUsuario` en `/graphql/admin` y después a `asignarSemestre` en `/graphql/academico`; si la segunda falla, muestra el error y ofrece reintentar solo la asignación. Al cambiar el rol: `cambiarRol` y después `asignarSemestre` (ESTUDIANTE o DOCENTE) o `retirarAsignacion` (ADMIN). |
| `infra` | Docker secret con la contraseña inicial de los usuarios de prueba para `auth-svc`; `edge-proxy` ya bloquea `/internal/*`. |

## Flujos

**Alta con semestre (ADR-0020 §1–2, [ADM-003]).**

1. `mf-admin` → `bff` `POST /graphql/admin` `crearUsuario`.
2. `bff` valida contra `admin.graphql` y reenvía a `admin-svc` con token `aud=admin-svc` (con `sid`).
3. `admin-svc` → `bff` `POST /internal/token/intercambio {aud: auth-svc}` → token `aud=auth-svc`, `act.sub=admin-svc`.
4. `admin-svc` → `auth-svc` crear usuario → `{usuario, passwordTemporal}`; `admin-svc` responde sin registrar la contraseña.
5. `mf-admin` → `bff` `POST /graphql/academico` `asignarSemestre({usuarioId: usuario.id, perfil, semestre, nombre})` → `academico-svc` (`aud=academico-svc`, rol `ADMIN`).

**Desactivación ([ADM-006], [ADM-007]).** `desactivarUsuario` → intercambio → `auth-svc` pasa a `SUSPENDIDO` y marca `REVOCADA` sus filas `sesion` → `admin-svc` → `bff` `POST /internal/sesiones/revocacion` → borra `user_sessions:{U}` y sus `sess:*`. Si el paso del `bff` falla, la mutación devuelve `INTERNAL_SERVER_ERROR`; repetirla es seguro. Cambio de rol: igual, con `cambiarRol`.

**Calificar ([ACA-005], [ACA-008], [ACA-009]).** `registrarCalificacion` comprueba, en este orden y con FORBIDDEN idéntico en cada fallo: rol `DOCENTE` y asignación de `sub` con perfil `DOCENTE` → asignación del estudiante con perfil `ESTUDIANTE` y mismo semestre → materia del mismo semestre. Después valida la nota (`BAD_USER_INPUT`) y hace un *upsert* por `(estudiante_ref, materia_id)`.

## Semillas

UUID fijos, compartidos por `auth-db` (`usuario.id`) y `academico-db` (`asignacion_semestre.usuario_ref`) (R10). Emails con el dominio reservado `.test` (RFC 2606); nombres ficticios. La contraseña inicial sale de un Docker secret (R12) y todos tienen `debe_cambiar = true`, así que el primer ingreso sigue el flujo de [AUT-015] y el enrolamiento obligatorio. El administrador no es semilla: lo crea `crear_admin` ([AUT-024]).

| UUID | Email | Nombre | Rol | Semestre |
|---|---|---|---|---|
| `00000000-0000-4000-8000-000000000101` | `docente.primero@universidad.test` | Docente Primero | `DOCENTE` | `PRIMERO` |
| `00000000-0000-4000-8000-000000000102` | `estudiante.primero.a@universidad.test` | Estudiante Primero A | `ESTUDIANTE` | `PRIMERO` |
| `00000000-0000-4000-8000-000000000103` | `estudiante.primero.b@universidad.test` | Estudiante Primero B | `ESTUDIANTE` | `PRIMERO` |
| `00000000-0000-4000-8000-000000000201` | `docente.segundo@universidad.test` | Docente Segundo | `DOCENTE` | `SEGUNDO` |
| `00000000-0000-4000-8000-000000000202` | `estudiante.segundo.a@universidad.test` | Estudiante Segundo A | `ESTUDIANTE` | `SEGUNDO` |
| `00000000-0000-4000-8000-000000000203` | `estudiante.segundo.b@universidad.test` | Estudiante Segundo B | `ESTUDIANTE` | `SEGUNDO` |

En los escenarios, `docente.primero`, `estudiante.primero.a`, etc. se refieren a estas filas.

**Materias** (`materia.codigo`, nombre):

| `PRIMERO` | `SEGUNDO` |
|---|---|
| `S1-PROG1` Programación I | `S2-PROG2` Programación II |
| `S1-CALC1` Cálculo I | `S2-CALC2` Cálculo II |
| `S1-DISC` Matemática Discreta | `S2-ESTD` Estructuras de Datos |
| `S1-COMU` Comunicación Oral y Escrita | `S2-FIS1` Física I |

**Notas iniciales** (registradas por el docente de su semestre): `estudiante.primero.a` 8.50 en `S1-PROG1` y 7.00 en `S1-DISC`; `estudiante.primero.b` 9.00 en `S1-PROG1` y 6.50 en `S1-COMU`; `estudiante.segundo.a` 7.75 en `S2-PROG2` y 8.00 en `S2-ESTD`; `estudiante.segundo.b` 6.00 en `S2-CALC2` y 9.25 en `S2-FIS1`. Ningún estudiante tiene nota en `S1-CALC1` ([ACA-005]).

**Libros:** los 32 de `docs/datos/libros.json` (60 ejemplares).

## Contratos

- Nuevos: `contracts/graphql/academico.graphql`, `biblioteca.graphql`, `admin.graphql` (1.0.0) y sus convenciones en `contracts/README.md`.
- Modificados: `contracts/token-interno/contrato.md` (intercambio, revocación, `act`, roles), `contracts/shell-api.md` (`Rol`), `contracts/openapi/bff-auth.yaml` 0.3.0 (roles), `auth-svc.yaml` 0.2.1 y `auth-bio.yaml` 0.2.1 (τ).
- Administración (tarea 2): `auth-svc.yaml` 0.3.0 con `/admin/usuarios*` (devuelve `rol_cambiado` para que `admin-svc` sepa si revocar; un usuario `SUSPENDIDO` recibe el 401 uniforme de `/password`) y `contracts/openapi/bff-interno.yaml` 0.1.0 con los dos endpoints internos.
- Pact: un contrato `bff`→servicio por cada SDL, como hasta ahora; uno nuevo `admin-svc`→`auth-svc` y `admin-svc`→`bff` interno.

## Diagramas afectados

1 (contexto: sin actor Bibliotecario; hecho en este cambio), 2 (contenedores: `admin-svc` → `bff` interno), 3 (paso 21, τ como distancia; hecho), 4 (propagación: intercambio de token y `act`), 5 (DFD: flujos P6 → P3 y P6 → P4 para administración), 6 (modelo de datos: `academico-db`, `biblioteca-db` y `rol.codigo`; hecho), 8 (ciclo de sesión: revocación por acción del administrador y por cambio de rol). Los diagramas 2, 4, 5 y 8 se revisan en la tarea 19.

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| El intercambio de token se convierte en una puerta para obtener tokens de `auth-svc` | Solo el par `admin-svc` → `auth-svc`, `ADMIN` y sesión `ACTIVA`, `exp` acotado por el token de origen, `act` obligatorio en `/admin/usuarios*` y rechazado fuera ([TOK-019], [TOK-020]). |
| La revocación falla tras suspender al usuario | Orden fijo y operaciones idempotentes; error visible para repetir ([ADM-007]); los tokens ya emitidos caducan en ≤ 300 s. Riesgo residual declarado en ADR-0020. |
| El usuario queda sin semestre si falla la segunda llamada | `asignarSemestre` idempotente; `mf-admin` ofrece reintentar; `miSemestre` devuelve `null` sin errores ([ACA-004]). |
| Rol del token y perfil de la asignación divergen (cambio de rol sin reasignar) | La autorización exige que coincidan; si no, no hay semestre ([ACA-004]). |
| Sobre-reserva del último ejemplar con peticiones concurrentes | Bloqueo de fila del libro en la transacción ([BIB-009]). |
| Enumeración de recursos ajenos por diferencia de errores | FORBIDDEN idéntico para ajeno e inexistente ([ACA-008], [BIB-008]). |
| La contraseña temporal se filtra en logs o cachés | Solo en la respuesta de `crearUsuario`; excluida de logs en `bff`, `admin-svc` y `auth-svc` ([ADM-008]); `mf-admin` no la persiste. |
| Quitar `BIBLIOTECARIO` del enum rompe a un emisor | Ningún usuario lo tiene; migración hacia adelante en `auth-svc` y retirada en el `bff` en la misma ola (tareas 9 y 10). |
