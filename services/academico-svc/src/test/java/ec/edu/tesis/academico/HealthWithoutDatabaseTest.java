package ec.edu.tesis.academico;

import static org.assertj.core.api.Assertions.assertThat;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.context.SpringBootTest;

/** Boots the whole application against a port where no database listens. */
@SpringBootTest(
    webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties = {
      "DB_HOST=127.0.0.1",
      "DB_PORT=1",
      "DB_NAME=academico",
      "DB_USER=academico",
      "DB_PASSWORD_FILE=src/test/resources/fake-db-password"
    })
class HealthWithoutDatabaseTest {

  @Value("${local.server.port}")
  int port;

  private HttpResponse<String> get(String path) throws IOException, InterruptedException {
    var request = HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + port + path)).build();
    return HttpClient.newHttpClient().send(request, HttpResponse.BodyHandlers.ofString());
  }

  @Test
  @DisplayName("R14: health answers 503 with only the error status when the database is down")
  void healthReportsErrorWithoutDetails() throws Exception {
    var response = get("/actuator/health");

    assertThat(response.statusCode()).isEqualTo(503);
    assertThat(response.body()).isEqualTo("{\"status\":\"error\"}");
  }

  @ParameterizedTest
  @ValueSource(
      strings = {
        "/actuator",
        "/actuator/env",
        "/actuator/info",
        "/actuator/health/db",
        "/actuator/health/liveness",
        "/graphiql"
      })
  @DisplayName("R15: nothing besides health is exposed")
  void exposesNothingElse(String path) throws Exception {
    assertThat(get(path).statusCode()).isEqualTo(404);
  }
}
