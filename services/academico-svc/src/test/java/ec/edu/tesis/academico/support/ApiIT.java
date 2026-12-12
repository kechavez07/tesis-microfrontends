package ec.edu.tesis.academico.support;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.graphql.test.tester.HttpGraphQlTester;
import org.springframework.http.client.reactive.JdkClientHttpConnector;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.reactive.server.WebTestClient;

/** Real HTTP, real security chain and the real database described by the DB_* variables. */
@SpringBootTest(
    webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties = "spring.flyway.enabled=true")
public abstract class ApiIT {

  @Value("${local.server.port}")
  int port;

  @DynamicPropertySource
  static void bff(DynamicPropertyRegistry registry) {
    registry.add("BFF_JWKS_URL", FakeBff::jwksUrl);
  }

  private String endpoint() {
    return "http://127.0.0.1:" + port + "/graphql";
  }

  protected HttpGraphQlTester as(String sub, String role) {
    var client =
        WebTestClient.bindToServer(new JdkClientHttpConnector())
            .baseUrl(endpoint())
            .defaultHeader("Authorization", "Bearer " + FakeBff.token(sub, role).es256())
            .build();
    return HttpGraphQlTester.create(client);
  }

  /** Raw POST, for requests that must be rejected before reaching GraphQL. */
  protected HttpResponse<String> post(Map<String, String> headers) throws Exception {
    return post(headers, "{ miSemestre { semestre } }");
  }

  protected HttpResponse<String> post(Map<String, String> headers, String query) throws Exception {
    var request =
        HttpRequest.newBuilder(URI.create(endpoint()))
            .header("Content-Type", "application/json")
            .POST(
                HttpRequest.BodyPublishers.ofString(
                    "{\"query\":\"" + query.replace("\"", "\\\"") + "\"}"));
    headers.forEach(request::header);
    return HttpClient.newHttpClient().send(request.build(), HttpResponse.BodyHandlers.ofString());
  }
}
