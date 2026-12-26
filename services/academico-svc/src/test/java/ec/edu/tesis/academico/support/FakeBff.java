package ec.edu.tesis.academico.support;

import com.nimbusds.jose.JOSEException;
import com.nimbusds.jose.JOSEObjectType;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.JWSSigner;
import com.nimbusds.jose.crypto.ECDSASigner;
import com.nimbusds.jose.crypto.MACSigner;
import com.nimbusds.jose.jwk.Curve;
import com.nimbusds.jose.jwk.ECKey;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.gen.ECKeyGenerator;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.PlainJWT;
import com.nimbusds.jwt.SignedJWT;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Date;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicInteger;

/** Stands in for the bff: publishes a JWKS and signs internal tokens as the contract describes. */
public final class FakeBff {

  public static final String ISSUER = "https://bff.internal";
  public static final String AUDIENCE = "academico-svc";

  private static final ECKey KEY = generate("test-key");
  private static final AtomicInteger FETCHES = new AtomicInteger();
  private static final HttpServer SERVER = start();

  private FakeBff() {}

  public static String jwksUrl() {
    return "http://127.0.0.1:" + SERVER.getAddress().getPort() + "/internal/jwks.json";
  }

  public static int jwksFetches() {
    return FETCHES.get();
  }

  public static Token token(String sub, String role) {
    return new Token(sub, role);
  }

  public static final class Token {
    private final String sub;
    private final String role;
    private String audience = AUDIENCE;
    private String issuer = ISSUER;
    private String type = "at+jwt";
    private String kid = KEY.getKeyID();
    private Instant expiresAt = Instant.now().plusSeconds(120);
    private long lifetimeSeconds = 240;
    private List<String> audiences;
    private List<String> roles;

    private Token(String sub, String role) {
      this.sub = sub;
      this.role = role;
    }

    public Token audience(String value) {
      this.audience = value;
      return this;
    }

    public Token issuer(String value) {
      this.issuer = value;
      return this;
    }

    public Token type(String value) {
      this.type = value;
      return this;
    }

    public Token kid(String value) {
      this.kid = value;
      return this;
    }

    public Token expiredAt(Instant value) {
      this.expiresAt = value;
      return this;
    }

    public Token lifetime(long seconds) {
      this.lifetimeSeconds = seconds;
      return this;
    }

    public Token audiences(String... values) {
      this.audiences = List.of(values);
      return this;
    }

    public Token roles(String... values) {
      this.roles = List.of(values);
      return this;
    }

    private JWTClaimsSet claims() {
      var claims =
          new JWTClaimsSet.Builder()
              .issuer(issuer)
              .subject(sub)
              .audience(audiences != null ? audiences : List.of(audience))
              .claim("amr", List.of("pwd", "otp"))
              .issueTime(Date.from(expiresAt.minusSeconds(lifetimeSeconds)))
              .expirationTime(Date.from(expiresAt))
              .jwtID(UUID.randomUUID().toString());
      claims.claim("roles", roles != null ? roles : role == null ? List.of() : List.of(role));
      return claims.build();
    }

    public String es256() {
      try {
        return sign(JWSAlgorithm.ES256, new ECDSASigner(KEY));
      } catch (JOSEException e) {
        throw new IllegalStateException(e);
      }
    }

    /** Algorithm confusion: HMAC keyed with the published public key. */
    public String hs256WithPublicKey() {
      try {
        return sign(JWSAlgorithm.HS256, new MACSigner(KEY.toECPublicKey().getEncoded()));
      } catch (JOSEException e) {
        throw new IllegalStateException(e);
      }
    }

    public String unsigned() {
      return new PlainJWT(claims()).serialize();
    }

    private String sign(JWSAlgorithm algorithm, JWSSigner signer) throws JOSEException {
      var header =
          new JWSHeader.Builder(algorithm).type(new JOSEObjectType(type)).keyID(kid).build();
      var jwt = new SignedJWT(header, claims());
      jwt.sign(signer);
      return jwt.serialize();
    }
  }

  private static ECKey generate(String kid) {
    try {
      return new ECKeyGenerator(Curve.P_256).keyID(kid).generate();
    } catch (JOSEException e) {
      throw new IllegalStateException(e);
    }
  }

  private static HttpServer start() {
    try {
      var server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
      server.createContext(
          "/internal/jwks.json",
          exchange -> {
            FETCHES.incrementAndGet();
            byte[] body = new JWKSet(KEY.toPublicJWK()).toString().getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(200, body.length);
            try (var out = exchange.getResponseBody()) {
              out.write(body);
            }
          });
      server.start();
      return server;
    } catch (IOException e) {
      throw new IllegalStateException(e);
    }
  }
}
