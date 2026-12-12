package ec.edu.tesis.academico;

import static ec.edu.tesis.academico.support.Seeds.DOCENTE_PRIMERO;
import static ec.edu.tesis.academico.support.Seeds.DOCENTE_SEGUNDO;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_A;

import ec.edu.tesis.academico.support.ApiIT;
import java.util.UUID;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class MiSemestreIT extends ApiIT {

  private static final String QUERY = "{ miSemestre { semestre materias { codigo } } }";

  private void assertSemester(String sub, String role, String semester, String... codes) {
    as(sub, role)
        .document(QUERY)
        .execute()
        .path("miSemestre.semestre")
        .entity(String.class)
        .isEqualTo(semester)
        .path("miSemestre.materias[*].codigo")
        .entityList(String.class)
        .hasSize(codes.length)
        .contains(codes);
  }

  @Test
  @DisplayName("[ACA-001] a student sees exactly the four subjects of PRIMERO")
  void studentSeesOwnSemester() {
    assertSemester(
        ESTUDIANTE_PRIMERO_A,
        "ESTUDIANTE",
        "PRIMERO",
        "S1-PROG1",
        "S1-CALC1",
        "S1-DISC",
        "S1-COMU");
  }

  @Test
  @DisplayName("[ACA-001] a teacher of SEGUNDO sees the subjects of SEGUNDO")
  void teacherSeesOwnSemester() {
    assertSemester(
        DOCENTE_SEGUNDO, "DOCENTE", "SEGUNDO", "S2-PROG2", "S2-CALC2", "S2-ESTD", "S2-FIS1");
  }

  @Test
  @DisplayName("[ACA-004] without assignment, or with a profile other than the role, no semester")
  void noSemester() {
    for (String sub : new String[] {UUID.randomUUID().toString(), DOCENTE_PRIMERO}) {
      as(sub, "ESTUDIANTE")
          .document("{ miSemestre { semestre } misCalificaciones { nota } }")
          .execute()
          .path("miSemestre")
          .valueIsNull()
          .path("misCalificaciones")
          .entityList(Object.class)
          .hasSize(0);
    }
  }
}
