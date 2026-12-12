package ec.edu.tesis.academico;

import static ec.edu.tesis.academico.support.Seeds.ESTUDIANTE_PRIMERO_A;
import static org.assertj.core.api.Assertions.assertThat;

import ec.edu.tesis.academico.support.ApiIT;
import ec.edu.tesis.academico.support.FakeBff;
import java.time.Instant;
import java.util.Map;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.test.annotation.DirtiesContext;

class TokenInternoIT extends ApiIT {

  private static FakeBff.Token token() {
    return FakeBff.token(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE");
  }

  private void assertRejected(String jwt) throws Exception {
    var response = post(Map.of("Authorization", "Bearer " + jwt));
    assertThat(response.statusCode()).isEqualTo(401);
    assertThat(response.body()).isEmpty();
  }

  @Test
  @DisplayName("[TOK-003] a token with the audience of another service is rejected")
  void foreignAudience() throws Exception {
    assertRejected(token().audience("biblioteca-svc").es256());
  }

  @Test
  @DisplayName("[TOK-004] alg=none and HS256 signed with the public key are rejected")
  void algorithmNotAllowed() throws Exception {
    assertRejected(token().unsigned());
    assertRejected(token().hs256WithPublicKey());
  }

  @Test
  @DisplayName("[TOK-005] an expired token is rejected")
  void expired() throws Exception {
    assertRejected(token().expiredAt(Instant.now().minusSeconds(60)).es256());
  }

  // A fresh decoder: the refresh rate limit is shared by the whole context.
  @DirtiesContext(methodMode = DirtiesContext.MethodMode.BEFORE_METHOD)
  @Test
  @DisplayName("[TOK-006] an unknown kid refreshes the JWKS once and is rejected")
  void unknownKid() throws Exception {
    as(ESTUDIANTE_PRIMERO_A, "ESTUDIANTE")
        .document("{ miSemestre { semestre } }")
        .executeAndVerify();
    int before = FakeBff.jwksFetches();

    assertRejected(token().kid("unknown").es256());

    assertThat(FakeBff.jwksFetches() - before).isEqualTo(1);
  }

  @Test
  @DisplayName("[TOK-007] identity headers without a token are ignored")
  void identityHeaders() throws Exception {
    var response = post(Map.of("X-User-Id", ESTUDIANTE_PRIMERO_A, "X-Roles", "ADMIN"));
    assertThat(response.statusCode()).isEqualTo(401);
  }

  @Test
  @DisplayName("[TOK-016] a token with sub=bff is rejected")
  void bffSubject() throws Exception {
    assertRejected(FakeBff.token("bff", null).es256());
  }

  @Test
  @DisplayName("R4: aud must be a single value and exp - iat at most 300 seconds")
  void audienceAndLifetimeBounds() throws Exception {
    assertRejected(token().audiences("academico-svc", "admin-svc").es256());
    assertRejected(token().lifetime(301).es256());
  }

  // A fresh decoder: the refresh rate limit is shared by the whole context.
  @DirtiesContext(methodMode = DirtiesContext.MethodMode.BEFORE_METHOD)
  @Test
  @DisplayName("[TOK-006] repeated unknown kids do not hammer the JWKS endpoint")
  void unknownKidIsRateLimited() throws Exception {
    assertRejected(token().kid("unknown-1").es256());
    int before = FakeBff.jwksFetches();

    for (int i = 0; i < 5; i++) {
      assertRejected(token().kid("unknown-" + i).es256());
    }

    assertThat(FakeBff.jwksFetches() - before).isLessThanOrEqualTo(1);
  }

  @Test
  @DisplayName("R4: a token with another typ or issuer is rejected")
  void wrongTypeOrIssuer() throws Exception {
    assertRejected(token().type("JWT").es256());
    assertRejected(token().issuer("https://other.internal").es256());
  }
}
