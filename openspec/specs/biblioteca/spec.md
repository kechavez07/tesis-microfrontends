# biblioteca — Especificación

## Propósito
Búsqueda en un catálogo fijo y reservas propias para estudiantes y docentes, con un máximo de tres reservas activas. Fuente: `docs/arquitectura/alcance-funcional.md` §4, `docs/datos/libros.json`, decisiones D5, D7 y D12, ADR-0011 y ADR-0022. Contrato: `contracts/graphql/biblioteca.graphql`.

Convenciones de todos los escenarios: las operaciones llegan por `POST /graphql/biblioteca` con una sesión `ACTIVA`, cookie y `X-CSRF-Token` válidos, salvo que el escenario diga otra cosa. «FORBIDDEN» es un error GraphQL con `extensions.code = "FORBIDDEN"` y un mensaje genérico, idéntico en todos los casos. El catálogo es el de las semillas ([BIB-011]) y ningún usuario tiene reservas al empezar cada escenario.

## Requisitos

### Requisito: Búsqueda en el catálogo
`biblioteca-svc` DEBE permitir a `ESTUDIANTE` y `DOCENTE` buscar libros por título o por autor y DEBE mostrar los ejemplares disponibles de cada uno.

#### Scenario: [BIB-001] Buscar por título o por autor sin distinguir mayúsculas
- **Nivel**: aceptacion
- **GIVEN** un estudiante semilla en `/biblioteca`
- **WHEN** busca «SOLEDAD» y después «garcía márquez»
- **THEN** las dos búsquedas devuelven «Cien años de soledad» (`BIB-0001`) con `ejemplares = 3` y `disponibles = 3`
- **AND** ninguna devuelve un libro cuyo título o autor no contenga el texto buscado

#### Scenario: [BIB-002] Parámetros de búsqueda fuera de rango
- **Nivel**: servicio
- **GIVEN** un token válido con `roles = ["DOCENTE"]`
- **WHEN** ejecuta `libros` con `busqueda` de 101 caracteres, con `busqueda` de solo espacios, con `limite = 0`, con `limite = 51` y con `desplazamiento = -1`
- **THEN** cada caso responde `BAD_USER_INPUT` sin datos
- **AND** `libros` sin argumentos devuelve `total = 32` y 20 elementos ordenados por título

### Requisito: Reservas con límite y disponibilidad
`biblioteca-svc` DEBE permitir a `ESTUDIANTE` y `DOCENTE` reservar un libro solo si tiene ejemplares disponibles y si el usuario tiene menos de tres reservas `ACTIVA`, con la comprobación y la escritura en una misma operación atómica.

#### Scenario: [BIB-003] Reservar un libro disponible
- **Nivel**: aceptacion
- **GIVEN** un docente semilla en `/biblioteca` y el libro `BIB-0001` con `disponibles = 3`
- **WHEN** lo reserva
- **THEN** ve la reserva en estado `ACTIVA`
- **AND** el libro muestra `disponibles = 2`

#### Scenario: [BIB-004] No se reserva un libro sin ejemplares
- **Nivel**: servicio
- **GIVEN** el libro `BIB-0005` (un ejemplar) ya reservado por otro usuario
- **WHEN** un estudiante ejecuta `reservar(codigoLibro: "BIB-0005")`
- **THEN** responde un error con `extensions.code = "SIN_EJEMPLARES"`
- **AND** no se crea ninguna reserva y `disponibles` sigue en 0

#### Scenario: [BIB-005] Máximo tres reservas activas
- **Nivel**: servicio
- **GIVEN** un estudiante con tres reservas `ACTIVA`
- **WHEN** ejecuta `reservar` sobre un libro con ejemplares disponibles
- **THEN** responde un error con `extensions.code = "LIMITE_RESERVAS"` y no se crea la reserva
- **AND** tras cancelar una de sus reservas, la misma operación crea la reserva

#### Scenario: [BIB-009] Dos reservas simultáneas del último ejemplar
- **Nivel**: servicio
- **GIVEN** el libro `BIB-0005` con `disponibles = 1`
- **WHEN** dos usuarios distintos ejecutan `reservar` sobre él a la vez (peticiones concurrentes)
- **THEN** exactamente una crea la reserva `ACTIVA` y la otra responde `SIN_EJEMPLARES`
- **AND** el libro queda con `disponibles = 0`, nunca negativo

### Requisito: Reservas propias (IDOR)
`biblioteca-svc` DEBE mostrar a cada usuario solo sus reservas y DEBE permitirle cancelar solo las propias. La respuesta a una reserva ajena DEBE ser idéntica a la de una inexistente (R4, R14).

#### Scenario: [BIB-006] Cada usuario ve solo sus reservas
- **Nivel**: aceptacion
- **GIVEN** un estudiante y un docente semilla con una reserva `ACTIVA` cada uno
- **WHEN** el estudiante abre «Mis reservas»
- **THEN** ve solo su reserva
- **AND** no ve la del docente

#### Scenario: [BIB-007] Cancelar una reserva propia libera el ejemplar
- **Nivel**: aceptacion
- **GIVEN** un estudiante con una reserva `ACTIVA` de `BIB-0001` y el libro con `disponibles = 2`
- **WHEN** la cancela desde «Mis reservas»
- **THEN** la reserva pasa a `CANCELADA` con `canceladaEn` y el libro vuelve a `disponibles = 3`
- **AND** volver a ejecutar `cancelarReserva` sobre ella devuelve la misma reserva `CANCELADA` sin cambiar `canceladaEn`

#### Scenario: [BIB-008] Nadie cancela una reserva ajena
- **Nivel**: servicio
- **GIVEN** una reserva `ACTIVA` del estudiante A y un token válido del estudiante B
- **WHEN** B ejecuta `cancelarReserva` con el `id` de la reserva de A, y otra vez con un UUID que no existe
- **THEN** ambas responden FORBIDDEN con el mismo mensaje
- **AND** la reserva de A sigue `ACTIVA` y los `disponibles` del libro no cambian

#### Scenario: [BIB-010] El administrador no opera en biblioteca
- **Nivel**: servicio
- **GIVEN** un token válido con `roles = ["ADMIN"]`
- **WHEN** ejecuta `libros`, `misReservas`, `reservar` y `cancelarReserva`
- **THEN** todas responden FORBIDDEN
- **AND** no se crea ni modifica ninguna reserva

### Requisito: Semillas del catálogo
`biblioteca-svc` DEBE cargar el catálogo desde `docs/datos/libros.json` de forma idempotente; el catálogo no cambia en ejecución.

#### Scenario: [BIB-011] Catálogo cargado desde libros.json
- **Nivel**: servicio
- **GIVEN** `biblioteca-db` vacía
- **WHEN** se ejecuta la carga de semillas dos veces
- **THEN** hay 32 libros con 60 ejemplares en total, con los `codigo`, `titulo`, `autor`, `anio`, `categoria` y `ejemplares` de `docs/datos/libros.json`
- **AND** la segunda ejecución no duplica ni modifica ninguna fila

### Requisito: `biblioteca-svc` responde los errores según el catálogo
`biblioteca-svc` DEBE responder cada error GraphQL solo con `message`, `path` y `extensions.code`, donde `extensions.code` pertenece a la lista `biblioteca` del catálogo y `message` es el del catálogo para ese código, en cualquier entorno. Una excepción no controlada DEBE responderse como `INTERNAL_SERVER_ERROR`. El servicio DEBE registrar la clase de la excepción y la traza con `correlation_id` igual al `X-Request-Id` recibido, sin `Authorization`, las variables de la operación ni los datos sensibles de R11.

#### Scenario: [BIB-012] Una excepción no controlada y un error de negocio salen con la forma y el mensaje del catálogo
- **Nivel**: servicio
- **GIVEN** `biblioteca-svc` recibe peticiones directas (sin pasar por el `bff`) con un token interno válido `aud=biblioteca-svc`, rol ESTUDIANTE y `X-Request-Id: 7f1c0a52-0000-4000-8000-000000000001`
- **AND** la dependencia (repositorio o cliente) que usa el resolver de `misReservas` falla en la prueba con una excepción no controlada cuyo mensaje contiene `SECRETO-PRUEBA` (por ejemplo, resolver el repositorio de reservas lanza `RuntimeException('SECRETO-PRUEBA')`)
- **WHEN** se ejecuta una operación que pide `misReservas`
- **THEN** la respuesta es 200 y su único error tiene `message` «Error interno» y `extensions` igual a `{"code": "INTERNAL_SERVER_ERROR"}`
- **AND** el cuerpo no contiene `SECRETO-PRUEBA`, el nombre de la clase de la excepción, `stacktrace`, `exception`, `debugMessage` ni `locations`
- **AND** el servicio escribe una línea de log con `correlation_id` `7f1c0a52-0000-4000-8000-000000000001` y la clase de la excepción, que no contiene el token interno
- **WHEN** un ESTUDIANTE ejecuta `reservar` sobre un libro con `disponibles = 0`
- **THEN** el error tiene `extensions` igual a `{"code": "SIN_EJEMPLARES"}` y `message` «No hay ejemplares disponibles», exactamente como en el catálogo
