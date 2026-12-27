package ec.edu.tesis.academico.security;

import com.nimbusds.jose.JOSEObjectType;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.jwk.source.JWKSource;
import com.nimbusds.jose.jwk.source.JWKSourceBuilder;
import com.nimbusds.jose.proc.DefaultJOSEObjectTypeVerifier;
import com.nimbusds.jose.proc.JWSVerificationKeySelector;
import com.nimbusds.jose.proc.SecurityContext;
import com.nimbusds.jwt.proc.DefaultJWTProcessor;
import java.net.MalformedURLException;
import java.net.URI;
import java.time.Duration;
import java.util.List;
import java.util.regex.Pattern;
import org.springframework.security.oauth2.core.OAuth2Error;
import org.springframework.security.oauth2.core.OAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2TokenValidatorResult;
import org.springframework.security.oauth2.jwt.BadJwtException;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtException;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;

/** Validation steps 1 to 6 of contracts/token-interno/contrato.md. */
final class InternalTokenDecoder {

  private static final String ISSUER = "https://bff.internal";
  private static final String AUDIENCE = "academico-svc";
  private static final Duration CLOCK_SKEW = Duration.ofSeconds(30);
  private static final Duration MAX_LIFETIME = Duration.ofSeconds(300);
  private static final Duration REFRESH_MIN_INTERVAL = Duration.ofSeconds(30);
  private static final Pattern UUID =
      Pattern.compile("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}");

  private InternalTokenDecoder() {}

  static JwtDecoder create(String jwksUrl) {
    var processor = new DefaultJWTProcessor<SecurityContext>();
    processor.setJWSTypeVerifier(new DefaultJOSEObjectTypeVerifier<>(new JOSEObjectType("at+jwt")));
    processor.setJWSKeySelector(
        new JWSVerificationKeySelector<>(JWSAlgorithm.ES256, keys(jwksUrl)));
    // Claims are checked by the validator below, not by Nimbus.
    processor.setJWTClaimsSetVerifier((claims, context) -> {});

    var decoder = new NimbusJwtDecoder(processor);
    decoder.setJwtValidator(claimsValidator());
    return token -> {
      try {
        return decoder.decode(token);
      } catch (BadJwtException e) {
        throw e;
      } catch (JwtException e) {
        // Fail closed with 401, also when the JWKS cannot be fetched.
        throw new BadJwtException("Token cannot be verified", e);
      }
    };
  }

  /** Cached until an unknown kid arrives, and refreshed with a rate limit. */
  private static JWKSource<SecurityContext> keys(String jwksUrl) {
    try {
      return JWKSourceBuilder.<SecurityContext>create(URI.create(jwksUrl).toURL())
          .cacheForever()
          .rateLimited(REFRESH_MIN_INTERVAL.toMillis())
          .build();
    } catch (MalformedURLException | IllegalArgumentException e) {
      throw new IllegalStateException("BFF_JWKS_URL is not a valid URL");
    }
  }

  private static OAuth2TokenValidator<Jwt> claimsValidator() {
    return jwt -> {
      var issuedAt = jwt.getIssuedAt();
      var expiresAt = jwt.getExpiresAt();
      boolean valid =
          ISSUER.equals(jwt.getClaimAsString("iss"))
              && List.of(AUDIENCE).equals(jwt.getAudience())
              && issuedAt != null
              && expiresAt != null
              && expiresAt.plus(CLOCK_SKEW).isAfter(java.time.Instant.now())
              && Duration.between(issuedAt, expiresAt).compareTo(MAX_LIFETIME) <= 0
              && jwt.getId() != null
              && jwt.getClaimAsStringList("roles") != null
              // Also rejects sub=bff, which only opens POST /password in auth-svc (TOK-016).
              && jwt.getSubject() != null
              && UUID.matcher(jwt.getSubject()).matches();
      return valid
          ? OAuth2TokenValidatorResult.success()
          : OAuth2TokenValidatorResult.failure(new OAuth2Error("invalid_token"));
    };
  }
}
