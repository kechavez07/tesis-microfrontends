# autorizacion-interna — Delta del cambio `tok-008-mis-reservas`

Fuente: issue #357. Contrato: `contracts/graphql/biblioteca.graphql` (`misReservas`).

## MODIFIED Requirements

### Requisito: Autorización por rol y propiedad
(Sin cambios en el texto del requisito.)

#### Scenario: [TOK-008] Mis reservas solo devuelve las del usuario
- **Nivel**: aceptacion
- **GIVEN** dos estudiantes con reservas
- **WHEN** el estudiante A consulta `misReservas`
- **THEN** solo recibe sus reservas
