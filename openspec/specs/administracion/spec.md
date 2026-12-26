# administracion — Especificación

## Propósito
Gestión de usuarios por el administrador: listar, crear con rol y semestre y contraseña temporal, cambiar el rol o el semestre y desactivar con revocación inmediata de sesiones. Fuente: `docs/arquitectura/alcance-funcional.md` §5 y «Datos de semillas», decisiones D5, D7 y D12, ADR-0011, ADR-0020 y ADR-0022. Contratos: `contracts/graphql/admin.graphql` y `contracts/graphql/academico.graphql` (asignación de semestre).

Convenciones de todos los escenarios: las operaciones llegan por `POST /graphql/admin` (o `/graphql/academico` donde se indica) con una sesión `ACTIVA`, cookie y `X-CSRF-Token` válidos, salvo que el escenario diga otra cosa. «FORBIDDEN» es un error GraphQL con `extensions.code = "FORBIDDEN"` y un mensaje genérico.

## Requisitos

### Requisito: Acceso solo para el administrador
`admin-svc` DEBE exigir el rol `ADMIN` en cada operación y DEBE rechazar las demás con FORBIDDEN sin llamar a `auth-svc` ni al `bff`.

#### Scenario: [ADM-001] El administrador lista los usuarios
- **Nivel**: aceptacion
- **GIVEN** el administrador inicial con sesión en `/admin`
- **WHEN** abre la lista de usuarios, que ejecuta `usuarios`
- **THEN** ve a los usuarios semilla con email, nombre, rol y estado, ordenados por email
- **AND** ninguna fila muestra contraseñas, hashes, secretos TOTP ni datos biométricos

#### Scenario: [ADM-002] Un usuario que no es administrador no accede a Administración
- **Nivel**: servicio
- **GIVEN** tokens válidos con `aud=admin-svc` y `roles` `["ESTUDIANTE"]` y `["DOCENTE"]`
- **WHEN** cada uno ejecuta `usuarios`, `crearUsuario`, `cambiarRol` y `desactivarUsuario`
- **THEN** todas responden FORBIDDEN
- **AND** `admin-svc` no llama a `POST /internal/token/intercambio`, a `auth-svc` ni a `POST /internal/sesiones/revocacion`

### Requisito: Alta de usuarios con rol, semestre y contraseña temporal
`admin-svc` DEBE crear el usuario en `auth-svc` con estado `ACTIVO`, el rol pedido y una contraseña temporal generada por `auth-svc` que se devuelve una sola vez. `mf-admin` DEBE asignar después el semestre con `asignarSemestre` en `/graphql/academico` usando el `usuario.id` devuelto (ADR-0020).

#### Scenario: [ADM-003] Crear un estudiante con semestre
- **Nivel**: aceptacion
- **GIVEN** el administrador inicial en `/admin`
- **WHEN** crea un usuario con email nuevo, rol `ESTUDIANTE` y semestre «Segundo semestre»
- **THEN** la pantalla muestra una vez la contraseña temporal y el usuario aparece en la lista con estado `ACTIVO`
- **AND** `asignaciones` en `/graphql/academico` devuelve para su `usuario.id` `perfil = ESTUDIANTE` y `semestre = SEGUNDO`
- **AND** al iniciar sesión con esa contraseña temporal recibe `siguiente_factor = "CAMBIO_PASSWORD"` ([AUT-015])

#### Scenario: [ADM-004] Email repetido o datos inválidos no crean usuario
- **Nivel**: servicio
- **GIVEN** un token válido con `roles = ["ADMIN"]`
- **WHEN** ejecuta `crearUsuario` con el email de un usuario existente (con otras mayúsculas), con un email sin `@` y con `nombreCompleto` vacío
- **THEN** responde `EMAIL_EN_USO` en el primer caso y `BAD_USER_INPUT` en los otros
- **AND** el número de usuarios en `auth-db` no cambia

#### Scenario: [ADM-008] La contraseña temporal no queda en claro en ningún sitio
- **Nivel**: servicio
- **GIVEN** un token válido con `roles = ["ADMIN"]`
- **WHEN** ejecuta `crearUsuario` y se capturan los logs de `bff`, `admin-svc` y `auth-svc` durante la operación
- **THEN** `passwordTemporal` tiene entre 12 y 256 caracteres y no aparece en ningún log ni en ninguna columna de `auth-db`
- **AND** `credencial_password` del usuario guarda un hash Argon2id con `debe_cambiar = true`

### Requisito: Cambio de rol y de semestre
`admin-svc` DEBE cambiar el rol en `auth-svc` y DEBE revocar todas las sesiones del usuario en el `bff`, porque la sesión guarda los roles con los que se emiten los tokens. El semestre se cambia con `asignarSemestre` en `/graphql/academico` ([ACA-006], [ACA-010]).

#### Scenario: [ADM-005] Cambiar el rol revoca las sesiones del usuario
- **Nivel**: servicio
- **GIVEN** `estudiante.segundo.b` con una sesión `ACTIVA` abierta y un token válido con `roles = ["ADMIN"]`
- **WHEN** el administrador ejecuta `cambiarRol(usuarioId: <su id>, rol: DOCENTE)` y `asignarSemestre` con `perfil = DOCENTE` en `/graphql/academico`
- **THEN** la siguiente petición de esa sesión a `/graphql/academico` responde 401 y `user_sessions:{usuario_id}` ya no existe en Redis
- **AND** en su siguiente ingreso la sesión tiene `roles = ["DOCENTE"]` y `estudiantesDeMiSemestre` devuelve a los estudiantes de `SEGUNDO`
- **AND** `cambiarRol` con el mismo rol que ya tiene no revoca ninguna sesión

### Requisito: Desactivación con revocación inmediata
`admin-svc` DEBE pasar el usuario a `SUSPENDIDO` en `auth-svc` y después revocar todas sus sesiones en el `bff`, en ese orden. Ambas operaciones DEBEN ser idempotentes, y si la revocación falla la mutación DEBE devolver un error genérico.

#### Scenario: [ADM-006] Desactivar a un usuario corta su sesión y su acceso
- **Nivel**: aceptacion
- **GIVEN** `docente.primero` con sesión abierta en otro navegador y el administrador en `/admin`
- **WHEN** el administrador lo desactiva
- **THEN** la lista lo muestra `SUSPENDIDO` y la siguiente petición del docente a `/graphql/academico` responde 401 y el shell lo lleva a `/sso`
- **AND** al volver a iniciar sesión con su contraseña recibe el mismo error genérico que con una contraseña incorrecta

#### Scenario: [ADM-007] Si la revocación falla, la desactivación se repite sin efectos dobles
- **Nivel**: servicio
- **GIVEN** un usuario con una sesión `ACTIVA` y el `bff` configurado para que `POST /internal/sesiones/revocacion` falle una vez
- **WHEN** el administrador ejecuta `desactivarUsuario` dos veces
- **THEN** la primera responde un error genérico, con el usuario ya `SUSPENDIDO` en `auth-db`
- **AND** la segunda responde el usuario `SUSPENDIDO`, la sesión queda revocada y `auditoria` tiene una sola transición a `SUSPENDIDO`

### Requisito: Semillas de usuarios
`auth-svc` DEBE cargar los usuarios de prueba de `design.md` («Semillas») con sus UUID fijos, de forma idempotente, con la contraseña inicial tomada de un Docker secret (R12) y `debe_cambiar = true`. El primer administrador lo crea el comando `crear_admin` ([AUT-024]).

#### Scenario: [ADM-009] Usuarios de prueba de los tres roles en ambos semestres
- **Nivel**: servicio
- **GIVEN** `auth-db` sin usuarios de prueba y el secreto de la contraseña inicial montado
- **WHEN** se ejecuta la carga de semillas dos veces
- **THEN** existen seis usuarios de prueba (`DOCENTE` y dos `ESTUDIANTE` por semestre) con los UUID y emails de `design.md`, cada uno con un solo rol y `debe_cambiar = true`
- **AND** la segunda ejecución no duplica ninguna fila, y sin el secreto la carga termina con error sin crear nada

### Requisito: `admin-svc` responde los errores según el catálogo
`admin-svc` DEBE responder cada error GraphQL solo con `message`, `path` y `extensions.code`, donde `extensions.code` pertenece a la lista `admin` del catálogo y `message` es el del catálogo para ese código, en cualquier entorno. Una excepción no controlada DEBE responderse como `INTERNAL_SERVER_ERROR`. El servicio DEBE registrar la clase de la excepción y la traza con `correlation_id` igual al `X-Request-Id` recibido, sin `Authorization`, las variables de la operación ni los datos sensibles de R11.

#### Scenario: [ADM-010] Una excepción no controlada y un error de negocio salen con la forma y el mensaje del catálogo
- **Nivel**: servicio
- **GIVEN** `admin-svc` recibe peticiones directas (sin pasar por el `bff`) con un token interno válido `aud=admin-svc`, rol ADMIN y `X-Request-Id: 7f1c0a52-0000-4000-8000-000000000001`
- **AND** la dependencia (repositorio o cliente) que usa el resolver de `usuarios` falla en la prueba con una excepción no controlada cuyo mensaje contiene `SECRETO-PRUEBA` (por ejemplo, `auth-svc` responde un cuerpo que no es JSON con ese texto)
- **WHEN** se ejecuta una operación que pide `usuarios`
- **THEN** la respuesta es 200 y su único error tiene `message` «Error interno» y `extensions` igual a `{"code": "INTERNAL_SERVER_ERROR"}`
- **AND** el cuerpo no contiene `SECRETO-PRUEBA`, el nombre de la clase de la excepción, `stacktrace`, `exception`, `debugMessage` ni `locations`
- **AND** el servicio escribe una línea de log con `correlation_id` `7f1c0a52-0000-4000-8000-000000000001` y la clase de la excepción, que no contiene el token interno
- **WHEN** un ADMIN ejecuta `crearUsuario` con un email ya registrado
- **THEN** el error tiene `extensions` igual a `{"code": "EMAIL_EN_USO"}` y `message` «El correo ya está registrado», exactamente como en el catálogo
