package ec.edu.tesis.academico;

import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_A;
import static org.assertj.core.api.Assertions.assertThat;

import ec.edu.tesis.academico.support.ApiIT;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class IntrospectionIT extends ApiIT {

  @Test
  @DisplayName("R15: introspection is disabled, even with a valid token")
  void introspectionIsDisabled() {
    var tester = as(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE");

    for (String query :
        new String[] {
          "{ __schema { types { name } } }", "{ __type(name: \"Materia\") { fields { name } } }"
        }) {
      tester
          .document(query)
          .execute()
          .errors()
          .satisfy(
              errors ->
                  assertThat(errors)
                      .singleElement()
                      .satisfies(
                          error -> {
                            assertThat(error.getMessage()).isEqualTo("Solicitud no válida");
                            assertThat(error.getExtensions())
                                .containsExactly(java.util.Map.entry("code", "BAD_USER_INPUT"));
                          }));
    }
  }
}
