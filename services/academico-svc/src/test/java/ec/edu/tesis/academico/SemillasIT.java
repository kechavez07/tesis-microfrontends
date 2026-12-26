package ec.edu.tesis.academico;

import static ec.edu.tesis.academico.support.Seeds.DOCENTE_PRIMERO;
import static ec.edu.tesis.academico.support.Seeds.DOCENTE_SEGUNDO;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_A;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_B;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_SEGUNDO_A;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_SEGUNDO_B;
import static org.assertj.core.api.Assertions.assertThat;

import ec.edu.tesis.academico.support.ApiIT;
import javax.sql.DataSource;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;

class SemillasIT extends ApiIT {

  private static final String SCHEMA = "aca_013";

  @Autowired DataSource dataSource;

  @Test
  @DisplayName("[ACA-013] seeds are loaded on an empty database and a second run adds nothing")
  void seedsAreIdempotent() {
    var jdbc = new JdbcTemplate(dataSource);
    jdbc.execute("DROP SCHEMA IF EXISTS " + SCHEMA + " CASCADE");
    var flyway = Flyway.configure().dataSource(dataSource).schemas(SCHEMA).load();

    flyway.migrate();
    flyway.migrate();

    assertThat(
            jdbc.queryForList(
                "SELECT semestre || ':' || count(*) FROM aca_013.materia GROUP BY semestre",
                String.class))
        .containsExactlyInAnyOrder("PRIMERO:4", "SEGUNDO:4");
    assertThat(
            jdbc.queryForList(
                "SELECT usuario_ref || ' ' || perfil || ' ' || semestre"
                    + " FROM aca_013.asignacion_semestre",
                String.class))
        .containsExactlyInAnyOrder(
            DOCENTE_PRIMERO + " DOCENTE PRIMERO",
            ESTUDIANTE_PRIMERO_A + " ESTUDIANTE PRIMERO",
            ESTUDIANTE_PRIMERO_B + " ESTUDIANTE PRIMERO",
            DOCENTE_SEGUNDO + " DOCENTE SEGUNDO",
            ESTUDIANTE_SEGUNDO_A + " ESTUDIANTE SEGUNDO",
            ESTUDIANTE_SEGUNDO_B + " ESTUDIANTE SEGUNDO");
    assertThat(
            jdbc.queryForList(
                "SELECT right(c.estudiante_ref::text, 3) || ' ' || m.codigo || ' ' || c.nota"
                    + " FROM aca_013.calificacion c JOIN aca_013.materia m ON m.id = c.materia_id",
                String.class))
        .containsExactlyInAnyOrder(
            "102 S1-PROG1 8.50",
            "102 S1-DISC 7.00",
            "103 S1-PROG1 9.00",
            "103 S1-COMU 6.50",
            "202 S2-PROG2 7.75",
            "202 S2-ESTD 8.00",
            "203 S2-CALC2 6.00",
            "203 S2-FIS1 9.25");
  }
}
