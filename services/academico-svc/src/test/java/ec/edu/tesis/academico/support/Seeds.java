package ec.edu.tesis.academico.support;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;
import org.springframework.jdbc.core.JdbcTemplate;

/** Fixed UUIDs of the seed users (change modulos-de-negocio, design.md, «Semillas»). */
public final class Seeds {

  public static final String DOCENTE_PRIMERO = "00000000-0000-4000-8000-000000000101";
  public static final String ESTUDIANTE_PRIMERO_A = "00000000-0000-4000-8000-000000000102";
  public static final String ESTUDIANTE_PRIMERO_B = "00000000-0000-4000-8000-000000000103";
  public static final String DOCENTE_SEGUNDO = "00000000-0000-4000-8000-000000000201";
  public static final String ESTUDIANTE_SEGUNDO_A = "00000000-0000-4000-8000-000000000202";
  public static final String ESTUDIANTE_SEGUNDO_B = "00000000-0000-4000-8000-000000000203";

  public static final String PROG1 = "10000000-0000-4000-8000-000000000101";
  public static final String CALC1 = "10000000-0000-4000-8000-000000000102";
  public static final String PROG2 = "10000000-0000-4000-8000-000000000201";

  private Seeds() {}

  /** Leaves the grades as the seeds do: tests that write share the database. */
  public static void restoreGrades(JdbcTemplate jdbc) {
    var seeded =
        Map.of(
            ESTUDIANTE_PRIMERO_A, Map.of("S1-PROG1", "8.50", "S1-DISC", "7.00"),
            ESTUDIANTE_PRIMERO_B, Map.of("S1-PROG1", "9.00", "S1-COMU", "6.50"),
            ESTUDIANTE_SEGUNDO_A, Map.of("S2-PROG2", "7.75", "S2-ESTD", "8.00"),
            ESTUDIANTE_SEGUNDO_B, Map.of("S2-CALC2", "6.00", "S2-FIS1", "9.25"));
    var keys = new ArrayList<String>();
    seeded.forEach(
        (student, grades) ->
            grades.forEach(
                (code, grade) -> {
                  keys.add("'" + student + " " + code + "'");
                  jdbc.update(
                      "UPDATE calificacion c SET nota = ?::numeric FROM materia m"
                          + " WHERE m.id = c.materia_id AND m.codigo = ?"
                          + " AND c.estudiante_ref = ?::uuid",
                      grade,
                      code,
                      student);
                }));
    jdbc.update(
        "DELETE FROM calificacion c USING materia m WHERE m.id = c.materia_id"
            + " AND c.estudiante_ref || ' ' || m.codigo NOT IN ("
            + String.join(",", keys)
            + ")");
  }

  /** Leaves the assignments as the seeds do. */
  public static void restoreAssignments(JdbcTemplate jdbc) {
    var seeded =
        List.of(
            new String[] {DOCENTE_PRIMERO, "DOCENTE", "PRIMERO", "Docente Primero"},
            new String[] {ESTUDIANTE_PRIMERO_A, "ESTUDIANTE", "PRIMERO", "Estudiante Primero A"},
            new String[] {ESTUDIANTE_PRIMERO_B, "ESTUDIANTE", "PRIMERO", "Estudiante Primero B"},
            new String[] {DOCENTE_SEGUNDO, "DOCENTE", "SEGUNDO", "Docente Segundo"},
            new String[] {ESTUDIANTE_SEGUNDO_A, "ESTUDIANTE", "SEGUNDO", "Estudiante Segundo A"},
            new String[] {ESTUDIANTE_SEGUNDO_B, "ESTUDIANTE", "SEGUNDO", "Estudiante Segundo B"});
    for (String[] row : seeded) {
      jdbc.update(
          "INSERT INTO asignacion_semestre (usuario_ref, perfil, semestre, nombre)"
              + " VALUES (?::uuid, ?, ?, ?) ON CONFLICT (usuario_ref) DO UPDATE SET"
              + " perfil = excluded.perfil, semestre = excluded.semestre,"
              + " nombre = excluded.nombre",
          (Object[]) row);
    }
    jdbc.update(
        "DELETE FROM asignacion_semestre WHERE usuario_ref::text NOT IN ("
            + seeded.stream().map(row -> "'" + row[0] + "'").collect(Collectors.joining(","))
            + ")");
  }

  /** Every column of every assignment, to assert that nothing changed. */
  public static List<String> assignments(JdbcTemplate jdbc) {
    return jdbc.queryForList(
        "SELECT concat_ws(' ', usuario_ref, perfil, semestre, nombre, actualizada_en)"
            + " FROM asignacion_semestre ORDER BY usuario_ref",
        String.class);
  }

  /** Every column of every grade, to assert that a rejected operation wrote nothing. */
  public static List<String> grades(JdbcTemplate jdbc) {
    return jdbc.queryForList(
        "SELECT concat_ws(' ', estudiante_ref, materia_id, nota, registrada_por, actualizada_en)"
            + " FROM calificacion ORDER BY estudiante_ref, materia_id",
        String.class);
  }
}
