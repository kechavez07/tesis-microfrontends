package ec.edu.tesis.academico;

import static ec.edu.tesis.academico.support.Seeds.DOCENTE_PRIMERO;
import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_A;
import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;

import ec.edu.tesis.academico.asignacion.AsignacionRepository;
import ec.edu.tesis.academico.support.ApiIT;
import ec.edu.tesis.academico.support.FakeBff;
import java.util.Map;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.skyscreamer.jsonassert.JSONAssert;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;
import org.springframework.test.context.bean.override.mockito.MockitoBean;

// ACA-014 lives in the delta of openspec/changes/errores-graphql-dominio. Bracket the ID once the
// change is archived into openspec/specs: trazabilidad.py rejects IDs it cannot find there.
@ExtendWith(OutputCaptureExtension.class)
class ErroresIT extends ApiIT {

  private static final String REQUEST_ID = "7f1c0a52-0000-4000-8000-000000000001";

  @MockitoBean AsignacionRepository asignaciones;

  private static Map<String, String> headers(String jwt) {
    return Map.of("Authorization", "Bearer " + jwt, "X-Request-Id", REQUEST_ID);
  }

  @Test
  @DisplayName("ACA-014 an unhandled exception is answered and logged without its detail")
  void unhandledException(CapturedOutput output) throws Exception {
    when(asignaciones.findById(any())).thenThrow(new IllegalStateException("SECRETO-PRUEBA"));
    var jwt = FakeBff.token(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE").es256();

    var response = post(headers(jwt), "{ miSemestre { semestre } }");

    assertThat(response.statusCode()).isEqualTo(200);
    JSONAssert.assertEquals(
        """
        {"errors":[{"message":"Error interno","path":["miSemestre"],
                    "extensions":{"code":"INTERNAL_SERVER_ERROR"}}],
         "data":{"miSemestre":null}}
        """,
        response.body(),
        true);
    assertThat(output.getAll().lines())
        .anySatisfy(
            line ->
                assertThat(line)
                    .contains("\"correlation_id\":\"" + REQUEST_ID + "\"")
                    .contains("java.lang.IllegalStateException"));
    // R11: neither the token nor the exception message reaches the log.
    assertThat(output.getAll()).doesNotContain(jwt).doesNotContain("SECRETO-PRUEBA");
  }

  @Test
  @DisplayName("ACA-014 a role that is not allowed gets the catalog FORBIDDEN")
  void forbiddenRole() throws Exception {
    var jwt = FakeBff.token(DOCENTE_PRIMERO, "DOCENTE").es256();

    var response = post(headers(jwt), "{ misCalificaciones { nota } }");

    JSONAssert.assertEquals(
        """
        {"errors":[{"message":"Operación no permitida","path":["misCalificaciones"],
                    "extensions":{"code":"FORBIDDEN"}}],
         "data":null}
        """,
        response.body(),
        true);
  }

  @Test
  @DisplayName("ACA-014 an invalid document is answered with the catalog BAD_USER_INPUT")
  void invalidDocument() throws Exception {
    var jwt = FakeBff.token(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE").es256();

    var response = post(headers(jwt), "{ noExiste }");

    JSONAssert.assertEquals(
        """
        {"errors":[{"message":"Solicitud no válida",
                    "extensions":{"code":"BAD_USER_INPUT"}}]}
        """,
        response.body(),
        true);
  }
}
