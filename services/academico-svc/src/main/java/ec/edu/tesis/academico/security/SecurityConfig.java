package ec.edu.tesis.academico.security;

import ec.edu.tesis.academico.config.ConfigurationException;
import jakarta.servlet.DispatcherType;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.core.convert.converter.Converter;
import org.springframework.core.env.Environment;
import org.springframework.http.HttpStatus;
import org.springframework.security.authentication.AbstractAuthenticationToken;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationConverter;
import org.springframework.security.oauth2.server.resource.authentication.JwtGrantedAuthoritiesConverter;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.security.web.SecurityFilterChain;

/** Resource server for the internal token (R4). The migrate profile has no web layer. */
@Configuration
@EnableMethodSecurity
@ConditionalOnWebApplication
public class SecurityConfig {

  private static final Logger log = LoggerFactory.getLogger(SecurityConfig.class);

  @Bean
  SecurityFilterChain filterChain(HttpSecurity http) throws Exception {
    // 401 with no detail for the caller; the audit line carries the correlation_id.
    AuthenticationEntryPoint unauthorized =
        (request, response, failure) -> {
          log.warn("event=token_rejected reason={}", failure.getClass().getSimpleName());
          response.setStatus(HttpStatus.UNAUTHORIZED.value());
        };

    return http
        // Bearer tokens only: no cookies, so CSRF does not apply (the bff enforces it).
        .csrf(csrf -> csrf.disable())
        .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
        .authorizeHttpRequests(
            requests ->
                requests
                    // The container's internal forward, so that a 404 stays a 404.
                    .dispatcherTypeMatchers(DispatcherType.ERROR)
                    .permitAll()
                    // Neither exposes anything besides health (R15).
                    .requestMatchers("/actuator/**", "/graphiql")
                    .permitAll()
                    .anyRequest()
                    .authenticated())
        .exceptionHandling(e -> e.authenticationEntryPoint(unauthorized))
        .oauth2ResourceServer(
            server ->
                server
                    .authenticationEntryPoint(unauthorized)
                    .jwt(jwt -> jwt.jwtAuthenticationConverter(authenticationConverter())))
        .build();
  }

  @Bean
  JwtDecoder jwtDecoder(Environment environment) {
    String jwksUrl = environment.getProperty("BFF_JWKS_URL");
    if (jwksUrl == null || jwksUrl.isBlank()) {
      throw new ConfigurationException("Missing required environment variable BFF_JWKS_URL");
    }
    return InternalTokenDecoder.create(jwksUrl);
  }

  private static Converter<Jwt, AbstractAuthenticationToken> authenticationConverter() {
    var authorities = new JwtGrantedAuthoritiesConverter();
    authorities.setAuthoritiesClaimName("roles");
    authorities.setAuthorityPrefix("ROLE_");
    var converter = new JwtAuthenticationConverter();
    converter.setJwtGrantedAuthoritiesConverter(authorities);
    return converter;
  }
}
