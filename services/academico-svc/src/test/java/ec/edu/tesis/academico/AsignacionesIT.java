package ec.edu.tesis.academico;

import static ec.edu.tesis.academico.support.Seeds.DOCENTE_PRIMERO;
import static ec.edu.tesis.academico.support.Seeds.DOCENTE_SEGUNDO;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_A;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_B;
import static org.assertj.core.api.Assertions.assertThat;

import ec.edu.tesis.academico.support.ApiIT;
import ec.edu.tesis.academico.support.Seeds;
import java.util.Collections;
import java.util.UUID;
import java.util.stream.Collectors;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.skyscreamer.jsonassert.JSONAssert;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;

class AsignacionesIT extends ApiIT {

  private static final String ADMIN = "00000000-0000-4000-8000-000000000001";
  private static final String FIELDS = "{ usuarioId perfil semestre nombre }";

  @Autowired JdbcTemplate jdbc;

  @BeforeEach
  @AfterEach
  void restore() {
    Seeds.restoreAssignments(jdbc);
  }

  private static String assign(String user, String profile, String semester, String name) {
    return "mutation { asignarSemestre(entrada: {usuarioId: \"%s\", perfil: %s, semestre: %s,"
            .formatted(user, profile, semester)
        + " nombre: \"%s\"}) %s }".formatted(name, FIELDS);
  }

  private static String remove(String user) {
    return "mutation { retirarAsignacion(usuarioId: \"%s\") }".formatted(user);
  }

  private static String list(String... users) {
    var ids =
        java.util.Arrays.stream(users).map(u -> "\"" + u + "\"").collect(Collectors.joining(","));
    return "{ asignaciones(usuarioIds: [%s]) %s }".formatted(ids, FIELDS);
  }

  private static String assignment(String user, String profile, String semester, String name) {
    return "{\"usuarioId\":\"%s\",\"perfil\":\"%s\",\"semestre\":\"%s\",\"nombre\":\"%s\"}"
        .formatted(user, profile, semester, name);
  }

  private void assertAdmin(String document, String data) throws Exception {
    JSONAssert.assertEquals("{\"data\":" + data + "}", body(ADMIN, "ADMIN", document), true);
  }

  private void assertBadInput(String field, String document) throws Exception {
    var before = Seeds.assignments(jdbc);

    JSONAssert.assertEquals(
        failed(field, "BAD_USER_INPUT", "Solicitud no válida"),
        body(ADMIN, "ADMIN", document),
        true);

    assertThat(Seeds.assignments(jdbc)).isEqualTo(before);
  }

  private void assertStudentsOf(String teacher, String... students) {
    as(teacher, "DOCENTE")
        .document("{ estudiantesDeMiSemestre { elementos { id } } }")
        .execute()
        .path("estudiantesDeMiSemestre.elementos[*].id")
        .entityList(String.class)
        .satisfies(ids -> assertThat(ids).contains(students));
  }

  @Test
  @DisplayName("[ACA-006] the teacher list follows the assignment and the grades remain")
  void teacherListFollowsAssignment() throws Exception {
    assertStudentsOf(DOCENTE_PRIMERO, ESTUDIANTE_PRIMERO_A);

    assertAdmin(
        assign(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE", "SEGUNDO", "Estudiante Primero A"),
        "{\"asignarSemestre\":"
            + assignment(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE", "SEGUNDO", "Estudiante Primero A")
            + "}");

    as(DOCENTE_PRIMERO, "DOCENTE")
        .document("{ estudiantesDeMiSemestre { elementos { id } } }")
        .execute()
        .path("estudiantesDeMiSemestre.elementos[*].id")
        .entityList(String.class)
        .containsExactly(ESTUDIANTE_PRIMERO_B);
    assertStudentsOf(DOCENTE_SEGUNDO, ESTUDIANTE_PRIMERO_A);
    as(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE")
        .document("{ misCalificaciones { materia { codigo } } }")
        .execute()
        .path("misCalificaciones[*].materia.codigo")
        .entityList(String.class)
        .contains("S1-PROG1", "S1-DISC");
  }

  @Test
  @DisplayName("[ACA-010] assigning twice is idempotent and removing twice returns true")
  void assignListAndRemove() throws Exception {
    var user = UUID.randomUUID().toString();
    var document = assign(user, "DOCENTE", "SEGUNDO", "Docente Nuevo");
    var expected = assignment(user, "DOCENTE", "SEGUNDO", "Docente Nuevo");

    assertAdmin(document, "{\"asignarSemestre\":" + expected + "}");
    assertAdmin(document, "{\"asignarSemestre\":" + expected + "}");
    assertAdmin(
        list(user, user, UUID.randomUUID().toString()), "{\"asignaciones\":[" + expected + "]}");

    assertAdmin(remove(user), "{\"retirarAsignacion\":true}");
    assertAdmin(remove(user), "{\"retirarAsignacion\":true}");
    assertAdmin(list(user), "{\"asignaciones\":[]}");
  }

  @Test
  @DisplayName("[ACA-010] assigning again replaces profile, semester and name")
  void assignmentIsReplaced() throws Exception {
    var user = UUID.randomUUID().toString();
    body(ADMIN, "ADMIN", assign(user, "DOCENTE", "SEGUNDO", "Antes"));

    body(ADMIN, "ADMIN", assign(user, "ESTUDIANTE", "PRIMERO", "Después"));

    assertAdmin(
        list(user),
        "{\"asignaciones\":[" + assignment(user, "ESTUDIANTE", "PRIMERO", "Después") + "]}");
  }

  @Test
  @DisplayName("[ACA-010] removing an assignment keeps the grades")
  void removalKeepsGrades() throws Exception {
    var before = Seeds.grades(jdbc);

    assertAdmin(remove(ESTUDIANTE_PRIMERO_A), "{\"retirarAsignacion\":true}");

    assertThat(Seeds.grades(jdbc)).isEqualTo(before);
  }

  @Test
  @DisplayName("[ACA-010] 0 or 101 identifiers are rejected and 100 are accepted")
  void listBounds() throws Exception {
    var id = UUID.randomUUID().toString();

    assertBadInput("asignaciones", list());
    assertBadInput("asignaciones", list(Collections.nCopies(101, id).toArray(String[]::new)));
    assertAdmin(list(Collections.nCopies(100, id).toArray(String[]::new)), "{\"asignaciones\":[]}");
  }

  @Test
  @DisplayName("[ACA-010] a name outside 1..150 characters is rejected")
  void nameBounds() throws Exception {
    var user = UUID.randomUUID().toString();

    assertBadInput("asignarSemestre", assign(user, "DOCENTE", "PRIMERO", ""));
    assertBadInput("asignarSemestre", assign(user, "DOCENTE", "PRIMERO", "a".repeat(151)));
    // 150 characters that take 300 UTF-16 units.
    var longest = "𝒜".repeat(150);
    assertAdmin(
        assign(user, "DOCENTE", "PRIMERO", longest),
        "{\"asignarSemestre\":" + assignment(user, "DOCENTE", "PRIMERO", longest) + "}");
  }

  @Test
  @DisplayName("[ACA-010] an identifier that is not a UUID is rejected")
  void malformedIdentifier() throws Exception {
    assertBadInput("asignarSemestre", assign("not-a-uuid", "DOCENTE", "PRIMERO", "Nombre"));
    assertBadInput("retirarAsignacion", remove("not-a-uuid"));
    assertBadInput("asignaciones", list("not-a-uuid"));
  }

  @Test
  @DisplayName("[ACA-011] students and teachers cannot read or change assignments")
  void onlyTheAdministrator() throws Exception {
    var before = Seeds.assignments(jdbc);
    String[][] callers = {{ESTUDIANTE_PRIMERO_A, "ESTUDIANTE"}, {DOCENTE_PRIMERO, "DOCENTE"}};

    for (String[] caller : callers) {
      String[][] operations = {
        {"asignarSemestre", assign(caller[0], "ESTUDIANTE", "SEGUNDO", "Propio")},
        {"asignarSemestre", assign(ESTUDIANTE_PRIMERO_B, "DOCENTE", "SEGUNDO", "Ajeno")},
        // Authorization comes before validation.
        {"asignarSemestre", assign("not-a-uuid", "DOCENTE", "PRIMERO", "")},
        {"retirarAsignacion", remove(ESTUDIANTE_PRIMERO_B)},
        {"asignaciones", list(caller[0])},
      };
      for (String[] operation : operations) {
        JSONAssert.assertEquals(
            failed(operation[0], "FORBIDDEN", "Operación no permitida"),
            body(caller[0], caller[1], operation[1]),
            true);
      }
    }

    assertThat(Seeds.assignments(jdbc)).isEqualTo(before);
  }
}
