package ec.edu.tesis.academico;

import static org.assertj.core.api.Assertions.assertThat;

import java.nio.file.Path;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class ContratoEsquemaTest {

  @Test
  @DisplayName("R6: the packaged schema is the contract, byte for byte")
  void schemaMatchesContract() {
    assertThat(Path.of("src/main/resources/graphql/academico.graphql"))
        .hasSameTextualContentAs(Path.of("../../contracts/graphql/academico.graphql"));
  }
}
