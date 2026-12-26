# autorizacion-interna — Delta del cambio `tok-008-009-reservas`

Fuente: issue #357. Contrato: `contracts/graphql/biblioteca.graphql` (`misReservas`).

## MODIFIED Requirements

### Requisito: Autorización por rol y propiedad
(Sin cambios en el texto del requisito.)

#### Scenario: [TOK-008] Mis reservas solo devuelve las del usuario
- **Nivel**: aceptacion
- **GIVEN** dos estudiantes con reservas
- **WHEN** el estudiante A consulta `misReservas`
- **THEN** solo recibe sus reservas

#### Scenario: [TOK-009] Acceso al recurso de otro usuario se rechaza (IDOR)
- **Nivel**: servicio
- **WHEN** el estudiante A pide por ID una reserva o una calificación del estudiante B
- **THEN** recibe `FORBIDDEN` y se registra en auditoría
