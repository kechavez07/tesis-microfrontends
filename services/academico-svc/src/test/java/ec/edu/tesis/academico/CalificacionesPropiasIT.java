package ec.edu.tesis.academico;

import static ec.edu.tesis.academico.support.Seeds.DOCENTE_PRIMERO;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_A;
import static org.assertj.core.api.Assertions.assertThat;

import ec.edu.tesis.academico.support.ApiIT;
import java.time.OffsetDateTime;
import java.util.UUID;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;

class CalificacionesPropiasIT extends ApiIT {

  private static final String QUERY =
      "{ misCalificaciones { estudianteId nota actualizadaEn materia { codigo } } }";

  @Autowired JdbcTemplate jdbc;

  @Test
  @DisplayName("[ACA-002] [ACA-007] a student sees only their own grades, with subject and date")
  void onlyOwnGrades() {
    var response = as(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE").document(QUERY).execute();

    response
        .path("misCalificaciones[*].estudianteId")
        .entityList(String.class)
        .containsExactly(ESTUDIANTE_PRIMERO_A, ESTUDIANTE_PRIMERO_A);
    response
        .path("misCalificaciones[*].materia.codigo")
        .entityList(String.class)
        .hasSize(2)
        .contains("S1-PROG1", "S1-DISC");
    response
        .path("misCalificaciones[0].actualizadaEn")
        .entity(String.class)
        .satisfies(value -> assertThat(OffsetDateTime.parse(value)).isNotNull());
  }

  @Test
  @DisplayName("[ACA-004] grades left without a matching assignment are not shown")
  void gradesWithoutAssignmentAreHidden() {
    var sub = UUID.randomUUID();
    jdbc.update(
        "INSERT INTO calificacion (estudiante_ref, materia_id, nota, registrada_por)"
            + " SELECT ?, id, 5, ?::uuid FROM materia WHERE codigo = 'S1-PROG1'",
        sub,
        DOCENTE_PRIMERO);

    as(sub.toString(), "ESTUDIANTE")
        .document(QUERY)
        .execute()
        .path("misCalificaciones")
        .entityList(Object.class)
        .hasSize(0);
  }
}
