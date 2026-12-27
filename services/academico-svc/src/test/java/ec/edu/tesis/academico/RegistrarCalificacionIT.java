package ec.edu.tesis.academico;

import static ec.edu.tesis.academico.support.Seeds.CALC1;
import static ec.edu.tesis.academico.support.Seeds.DOCENTE_PRIMERO;
import static ec.edu.tesis.academico.support.Seeds.DOCENTE_SEGUNDO;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_A;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_B;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_SEGUNDO_A;
import static ec.edu.tesis.academico.support.Seeds.PROG1;
import static ec.edu.tesis.academico.support.Seeds.PROG2;
import static org.assertj.core.api.Assertions.assertThat;

import ec.edu.tesis.academico.support.ApiIT;
import ec.edu.tesis.academico.support.FakeBff;
import ec.edu.tesis.academico.support.Seeds;
import java.time.OffsetDateTime;
import java.util.UUID;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.skyscreamer.jsonassert.JSONAssert;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;

class RegistrarCalificacionIT extends ApiIT {

  @Autowired JdbcTemplate jdbc;

  @BeforeEach
  @AfterEach
  void restore() {
    Seeds.restoreGrades(jdbc);
  }

  private static String register(String student, String subject, String grade) {
    return "mutation { registrarCalificacion(entrada: {estudianteId: \"%s\", materiaId: \"%s\","
            .formatted(student, subject)
        + " nota: "
        + grade
        + "}) { estudianteId nota actualizadaEn materia { codigo } } }";
  }

  private void assertRejected(String sub, String role, String document, String code, String message)
      throws Exception {
    var before = Seeds.grades(jdbc);

    JSONAssert.assertEquals(
        failed("registrarCalificacion", code, message), body(sub, role, document), true);

    assertThat(Seeds.grades(jdbc)).isEqualTo(before);
  }

  private void assertForbidden(String sub, String role, String student, String subject)
      throws Exception {
    assertRejected(
        sub, role, register(student, subject, "9"), "FORBIDDEN", "Operación no permitida");
  }

  private OffsetDateTime registerForB(String grade) {
    var response =
        as(DOCENTE_PRIMERO, "DOCENTE")
            .document(register(ESTUDIANTE_PRIMERO_B, CALC1, grade))
            .execute();
    response
        .path("registrarCalificacion.estudianteId")
        .entity(String.class)
        .isEqualTo(ESTUDIANTE_PRIMERO_B)
        .path("registrarCalificacion.materia.codigo")
        .entity(String.class)
        .isEqualTo("S1-CALC1")
        .path("registrarCalificacion.nota")
        .entity(Double.class)
        .isEqualTo(Double.valueOf(grade));
    return OffsetDateTime.parse(
        response.path("registrarCalificacion.actualizadaEn").entity(String.class).get());
  }

  @Test
  @DisplayName("[ACA-005] a teacher registers a grade and then replaces it")
  void registerAndReplace() {
    var first = registerForB("7.5");
    var second = registerForB("8.25");

    assertThat(second).isAfter(first);
    as(ESTUDIANTE_PRIMERO_B, "ESTUDIANTE")
        .document("{ misCalificaciones { nota materia { codigo } } }")
        .execute()
        .path("misCalificaciones[?(@.materia.codigo=='S1-CALC1')].nota")
        .entityList(Double.class)
        .containsExactly(8.25);
    assertThat(
            jdbc.queryForObject(
                "SELECT registrada_por::text FROM calificacion"
                    + " WHERE estudiante_ref = ?::uuid AND materia_id = ?::uuid",
                String.class,
                ESTUDIANTE_PRIMERO_B,
                CALC1))
        .isEqualTo(DOCENTE_PRIMERO);
  }

  @Test
  @DisplayName("[ACA-008] a student of another semester or unknown gets the same FORBIDDEN")
  void foreignOrUnknownStudent() throws Exception {
    for (String student :
        new String[] {ESTUDIANTE_SEGUNDO_A, UUID.randomUUID().toString(), "not-a-uuid"}) {
      assertForbidden(DOCENTE_PRIMERO, "DOCENTE", student, PROG1);
    }
  }

  @Test
  @DisplayName("[ACA-008] a user who is not assigned as a student cannot be graded")
  void targetIsNotAStudent() throws Exception {
    assertForbidden(DOCENTE_PRIMERO, "DOCENTE", DOCENTE_PRIMERO, PROG1);
  }

  @Test
  @DisplayName("[ACA-009] a subject of another semester or unknown gets the same FORBIDDEN")
  void foreignOrUnknownSubject() throws Exception {
    for (String subject : new String[] {PROG2, UUID.randomUUID().toString(), "not-a-uuid"}) {
      assertForbidden(DOCENTE_PRIMERO, "DOCENTE", ESTUDIANTE_PRIMERO_A, subject);
    }
  }

  @Test
  @DisplayName("[ACA-008] only a teacher with a matching assignment can grade")
  void callerWithoutRoleOrSemester() throws Exception {
    assertForbidden(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE", ESTUDIANTE_PRIMERO_A, PROG1);
    assertForbidden(ESTUDIANTE_PRIMERO_A, "DOCENTE", ESTUDIANTE_PRIMERO_B, PROG1);
    assertForbidden(UUID.randomUUID().toString(), "DOCENTE", ESTUDIANTE_PRIMERO_A, PROG1);
    assertForbidden(DOCENTE_SEGUNDO, "DOCENTE", ESTUDIANTE_PRIMERO_A, PROG1);
  }

  @Test
  @DisplayName("[ACA-008] holding both roles does not turn a student assignment into a teacher")
  void bothRolesWithStudentAssignment() throws Exception {
    var token = FakeBff.token(ESTUDIANTE_PRIMERO_A, null).roles("DOCENTE", "ESTUDIANTE");
    var before = Seeds.grades(jdbc);

    JSONAssert.assertEquals(
        failed("registrarCalificacion", "FORBIDDEN", "Operación no permitida"),
        body(token, register(ESTUDIANTE_PRIMERO_B, PROG1, "1")),
        true);

    assertThat(Seeds.grades(jdbc)).isEqualTo(before);
  }

  @Test
  @DisplayName("[ACA-012] a grade out of range or with three decimals changes nothing")
  void invalidGrade() throws Exception {
    for (String grade : new String[] {"-0.01", "10.01", "7.125"}) {
      assertRejected(
          DOCENTE_PRIMERO,
          "DOCENTE",
          register(ESTUDIANTE_PRIMERO_A, PROG1, grade),
          "BAD_USER_INPUT",
          "Solicitud no válida");
    }
  }

  @Test
  @DisplayName("[ACA-012] the bounds 0 and 10 are accepted")
  void boundsAreValid() {
    for (String grade : new String[] {"0", "10"}) {
      as(DOCENTE_PRIMERO, "DOCENTE")
          .document(register(ESTUDIANTE_PRIMERO_A, PROG1, grade))
          .execute()
          .path("registrarCalificacion.nota")
          .entity(Double.class)
          .isEqualTo(Double.valueOf(grade));
    }
  }

  @Test
  @DisplayName("[ACA-008] ownership is checked before the value of the grade")
  void authorizationComesFirst() throws Exception {
    assertRejected(
        DOCENTE_PRIMERO,
        "DOCENTE",
        register(ESTUDIANTE_SEGUNDO_A, PROG1, "11"),
        "FORBIDDEN",
        "Operación no permitida");
  }
}
