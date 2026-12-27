# composicion-frontend — Delta del cambio `ajustes-version-1`

Fuente: issue #357, ADR-0015. Contrato: `contracts/shell-api.md`.

## MODIFIED Requirements

### Requisito: Aislamiento de los módulos montados
(Sin cambios en el texto del requisito.)

#### Scenario: [FE-022] Ningún nodo de un módulo queda fuera de su shadowRoot
- **Nivel**: aceptacion
- **GIVEN** una sesión `ACTIVA` con rol ESTUDIANTE y el shell cargado en `/`
- **WHEN** abre `/academico` y «Mis calificaciones», y en `/biblioteca` busca, reserva y cancela un libro
- **THEN** `mf-academico` y `mf-biblioteca` tienen `shadowRoot` abierto, su contenido está dentro de él y el elemento no tiene hijos fuera
- **AND** los hijos de `document.body` y los `<style>` de `document.head` son los mismos antes y después del recorrido
