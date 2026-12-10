# academico — Especificación (capacidad nueva del cambio `modulos-de-negocio`)

## Propósito
Consulta de materias y notas por el estudiante, calificación por el docente de su semestre y asignación de semestre por el administrador, con autorización por rol y propiedad. Fuente: `docs/arquitectura/alcance-funcional.md` §3, decisiones D5, D7 y D12, ADR-0011 y ADR-0020. Contrato: `contracts/graphql/academico.graphql`.

Convenciones de todos los escenarios: las operaciones llegan por `POST /graphql/academico` con una sesión `ACTIVA`, cookie y `X-CSRF-Token` válidos, salvo que el escenario diga otra cosa. «FORBIDDEN» es un error GraphQL con `extensions.code = "FORBIDDEN"` y un mensaje genérico, idéntico en todos los casos. Los datos son los de las semillas ([ACA-013]).

## ADDED Requirements

### Requisito: El estudiante consulta solo sus datos
`academico-svc` DEBE responder al estudiante con las materias de su semestre asignado y solo sus propias notas, identificándolo exclusivamente por el `sub` del token interno.

#### Scenario: [ACA-001] El estudiante ve las materias de su semestre
- **Nivel**: aceptacion
- **GIVEN** el estudiante semilla `estudiante.primero.a` asignado a `PRIMERO`
- **WHEN** abre `/academico` y la pantalla ejecuta `miSemestre`
- **THEN** ve «Primer semestre» y exactamente las cuatro materias de `PRIMERO`
- **AND** no ve ninguna materia de `SEGUNDO`

#### Scenario: [ACA-002] El estudiante ve sus calificaciones
- **Nivel**: aceptacion
- **GIVEN** el estudiante semilla `estudiante.primero.a` con dos notas iniciales
- **WHEN** abre «Mis calificaciones», que ejecuta `misCalificaciones`
- **THEN** ve sus dos notas con su materia
- **AND** todas las `Calificacion` de la respuesta tienen `estudianteId` igual a su propio `usuario.id`

#### Scenario: [ACA-004] Sin asignación o con perfil distinto del rol no hay semestre
- **Nivel**: servicio
- **GIVEN** un token válido con `roles = ["ESTUDIANTE"]` cuyo `sub` no tiene asignación, y otro con `roles = ["ESTUDIANTE"]` cuyo `sub` está asignado con `perfil = DOCENTE`
- **WHEN** cada uno ejecuta `miSemestre` y `misCalificaciones`
- **THEN** `miSemestre` es `null` y `misCalificaciones` es una lista vacía en ambos casos

### Requisito: El docente gestiona las notas de su semestre
`academico-svc` DEBE mostrar al docente los estudiantes asignados en ese momento a su semestre y DEBE permitirle registrar o reemplazar una nota entre 0 y 10 de cualquiera de ellos en cualquier materia de su semestre, y nada fuera de eso.

#### Scenario: [ACA-003] El docente ve a los estudiantes de su semestre
- **Nivel**: aceptacion
- **GIVEN** el docente semilla `docente.primero` asignado a `PRIMERO`
- **WHEN** abre `/academico`, que ejecuta `estudiantesDeMiSemestre`
- **THEN** ve exactamente a los estudiantes semilla asignados a `PRIMERO`, con sus notas de materias de `PRIMERO`
- **AND** no ve a ningún estudiante asignado a `SEGUNDO`

#### Scenario: [ACA-005] El docente registra y después edita una nota
- **Nivel**: aceptacion
- **GIVEN** el docente semilla `docente.primero` y el estudiante `estudiante.primero.b` sin nota en la materia `S1-CALC1`
- **WHEN** registra 7.5 en esa materia y después la cambia a 8.25
- **THEN** el estudiante ve una sola nota en `S1-CALC1`, con valor 8.25
- **AND** `actualizadaEn` de esa nota es posterior a la del registro inicial

#### Scenario: [ACA-006] La lista del docente sigue al semestre asignado
- **Nivel**: servicio
- **GIVEN** `estudiante.primero.a` asignado a `PRIMERO`, visible en `estudiantesDeMiSemestre` de `docente.primero`
- **WHEN** un ADMIN ejecuta `asignarSemestre` para ese estudiante con `perfil = ESTUDIANTE` y `semestre = SEGUNDO`
- **THEN** la siguiente `estudiantesDeMiSemestre` de `docente.primero` ya no lo incluye y la de `docente.segundo` sí
- **AND** sus notas de `PRIMERO` siguen en `misCalificaciones` del estudiante

#### Scenario: [ACA-012] Nota fuera de rango se rechaza sin escribir
- **Nivel**: servicio
- **GIVEN** el docente semilla `docente.primero` y un estudiante y una materia de `PRIMERO`
- **WHEN** ejecuta `registrarCalificacion` con `nota` -0.01, 10.01 o 7.125
- **THEN** recibe un error con `extensions.code = "BAD_USER_INPUT"` en cada caso
- **AND** la nota de ese estudiante en esa materia no cambia

### Requisito: Autorización por propiedad en académico (IDOR)
`academico-svc` DEBE rechazar con FORBIDDEN, sin leer datos ajenos ni escribir nada, toda operación cuyo rol no corresponda o cuyo objetivo no pertenezca al semestre de quien llama. La respuesta DEBE ser idéntica cuando el objetivo es ajeno y cuando no existe (R4, R14).

#### Scenario: [ACA-007] Un estudiante no ve notas ajenas
- **Nivel**: servicio
- **GIVEN** un token válido de `estudiante.primero.a` (`roles = ["ESTUDIANTE"]`)
- **WHEN** ejecuta `estudiantesDeMiSemestre` y, con el mismo token, `misCalificaciones`
- **THEN** `estudiantesDeMiSemestre` responde FORBIDDEN sin datos
- **AND** `misCalificaciones` no contiene ninguna nota cuyo `estudianteId` sea distinto de su `sub`, aunque `estudiante.primero.b` tenga notas en las mismas materias

#### Scenario: [ACA-008] Un docente no califica a un estudiante de otro semestre
- **Nivel**: servicio
- **GIVEN** un token válido de `docente.primero`
- **WHEN** ejecuta `registrarCalificacion` para `estudiante.segundo.a` en una materia de `PRIMERO`, y otra vez con un `estudianteId` que no existe
- **THEN** ambas responden FORBIDDEN con el mismo mensaje
- **AND** no se crea ni modifica ninguna nota

#### Scenario: [ACA-009] Un docente no califica una materia de otro semestre
- **Nivel**: servicio
- **GIVEN** un token válido de `docente.primero` y `estudiante.primero.a`
- **WHEN** ejecuta `registrarCalificacion` para ese estudiante en una materia de `SEGUNDO`
- **THEN** responde FORBIDDEN
- **AND** no se crea ni modifica ninguna nota

#### Scenario: [ACA-011] Solo el administrador asigna semestres
- **Nivel**: servicio
- **GIVEN** tokens válidos con `roles = ["ESTUDIANTE"]` y `roles = ["DOCENTE"]`
- **WHEN** cada uno ejecuta `asignarSemestre` (incluso sobre su propio `sub`), `retirarAsignacion` y `asignaciones`
- **THEN** todas responden FORBIDDEN
- **AND** ninguna asignación cambia

### Requisito: El administrador asigna el semestre por UUID lógico
`academico-svc` DEBE permitir solo al rol `ADMIN` crear, reemplazar, retirar y consultar asignaciones, identificando al usuario por el UUID de `usuario.id` de `auth-svc`, sin consultar `auth-svc` (R10, ADR-0020).

#### Scenario: [ACA-010] El administrador asigna y consulta el semestre
- **Nivel**: servicio
- **GIVEN** un token válido con `roles = ["ADMIN"]` y un UUID `U` sin asignación
- **WHEN** ejecuta dos veces `asignarSemestre` con `{usuarioId: U, perfil: DOCENTE, semestre: SEGUNDO, nombre: "Docente Nuevo"}` y después `asignaciones(usuarioIds: [U])`
- **THEN** las dos mutaciones devuelven la misma asignación y `asignaciones` devuelve exactamente una, con `perfil = DOCENTE` y `semestre = SEGUNDO`
- **AND** `asignaciones` con 0 o con 101 identificadores responde `BAD_USER_INPUT`
- **AND** `retirarAsignacion(usuarioId: U)` ejecutada dos veces devuelve `true` las dos veces y después `asignaciones(usuarioIds: [U])` es una lista vacía

### Requisito: Semillas académicas
`academico-svc` DEBE cargar con su migración o comando de semillas los dos semestres, las materias, las asignaciones de los usuarios de prueba y sus notas iniciales, con los UUID fijos de `design.md` («Semillas»), de forma idempotente.

#### Scenario: [ACA-013] Semillas académicas cargadas e idempotentes
- **Nivel**: servicio
- **GIVEN** `academico-db` vacía
- **WHEN** se ejecuta la carga de semillas dos veces
- **THEN** hay cuatro materias en `PRIMERO` y cuatro en `SEGUNDO`, seis asignaciones (un docente y dos estudiantes por semestre) con los UUID de `design.md` y dos notas iniciales por estudiante
- **AND** la segunda ejecución no duplica ninguna fila
