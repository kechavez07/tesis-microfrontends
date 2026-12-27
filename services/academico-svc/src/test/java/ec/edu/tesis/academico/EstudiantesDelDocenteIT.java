package ec.edu.tesis.academico;

import static ec.edu.tesis.academico.support.Seeds.DOCENTE_PRIMERO;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_A;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_B;
import static ec.edu.tesis.academico.support.Seeds.PROG2;

import ec.edu.tesis.academico.support.ApiIT;
import ec.edu.tesis.academico.support.FakeBff;
import ec.edu.tesis.academico.support.Seeds;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.skyscreamer.jsonassert.JSONAssert;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;

class EstudiantesDelDocenteIT extends ApiIT {

  @Autowired JdbcTemplate jdbc;

  @BeforeEach
  @AfterEach
  void restore() {
    Seeds.restoreGrades(jdbc);
  }

  private static String query(String arguments) {
    return "{ estudiantesDeMiSemestre"
        + arguments
        + " { total elementos { id nombre calificaciones { materia { codigo } } } } }";
  }

  @Test
  @DisplayName("[ACA-003] a teacher sees the students of their semester and only its grades")
  void studentsOfOwnSemester() {
    jdbc.update(
        "INSERT INTO calificacion (estudiante_ref, materia_id, nota, registrada_por)"
            + " VALUES (?::uuid, ?::uuid, 5, ?::uuid)",
        ESTUDIANTE_PRIMERO_A,
        PROG2,
        DOCENTE_PRIMERO);

    var response = as(DOCENTE_PRIMERO, "DOCENTE").document(query("")).execute();

    response.path("estudiantesDeMiSemestre.total").entity(Integer.class).isEqualTo(2);
    response
        .path("estudiantesDeMiSemestre.elementos[*].id")
        .entityList(String.class)
        .containsExactly(ESTUDIANTE_PRIMERO_A, ESTUDIANTE_PRIMERO_B);
    response
        .path("estudiantesDeMiSemestre.elementos[*].nombre")
        .entityList(String.class)
        .containsExactly("Estudiante Primero A", "Estudiante Primero B");
    response
        .path("estudiantesDeMiSemestre.elementos[0].calificaciones[*].materia.codigo")
        .entityList(String.class)
        .hasSize(2)
        .contains("S1-PROG1", "S1-DISC");
  }

  @Test
  @DisplayName("[ACA-003] the list is paginated and total counts every student")
  void pagination() {
    var response =
        as(DOCENTE_PRIMERO, "DOCENTE").document(query("(limite: 1, desplazamiento: 1)")).execute();

    response.path("estudiantesDeMiSemestre.total").entity(Integer.class).isEqualTo(2);
    response
        .path("estudiantesDeMiSemestre.elementos[*].id")
        .entityList(String.class)
        .containsExactly(ESTUDIANTE_PRIMERO_B);
  }

  @Test
  @DisplayName("[ACA-003] limite outside 1..100 or a negative desplazamiento is rejected")
  void paginationBounds() throws Exception {
    for (String arguments :
        new String[] {"(limite: 0)", "(limite: 101)", "(desplazamiento: -1)", "(limite: null)"}) {
      JSONAssert.assertEquals(
          failed("estudiantesDeMiSemestre", "BAD_USER_INPUT", "Solicitud no válida"),
          body(DOCENTE_PRIMERO, "DOCENTE", query(arguments)),
          true);
    }
  }

  @Test
  @DisplayName("[ACA-007] a student cannot list the students of a semester")
  void studentIsForbidden() throws Exception {
    JSONAssert.assertEquals(
        failed("estudiantesDeMiSemestre", "FORBIDDEN", "Operación no permitida"),
        body(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE", query("")),
        true);
  }

  @Test
  @DisplayName("[ACA-003] a teacher without a matching assignment sees nobody")
  void teacherWithoutSemester() {
    for (String sub : new String[] {UUID.randomUUID().toString(), ESTUDIANTE_PRIMERO_A}) {
      as(sub, "DOCENTE")
          .document(query(""))
          .execute()
          .path("estudiantesDeMiSemestre.total")
          .entity(Integer.class)
          .isEqualTo(0)
          .path("estudiantesDeMiSemestre.elementos")
          .entityList(Object.class)
          .hasSize(0);
    }
  }

  @Test
  @DisplayName("[ACA-007] holding both roles does not turn a student assignment into a teacher")
  void bothRolesWithStudentAssignment() throws Exception {
    var token = FakeBff.token(ESTUDIANTE_PRIMERO_A, null).roles("DOCENTE", "ESTUDIANTE");

    JSONAssert.assertEquals(
        "{\"data\":{\"estudiantesDeMiSemestre\":{\"total\":0}}}",
        body(token, "{ estudiantesDeMiSemestre { total } }"),
        true);
  }
}
