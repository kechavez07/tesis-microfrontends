package ec.edu.tesis.academico;

import static org.assertj.core.api.Assertions.assertThatThrownBy;

import ec.edu.tesis.academico.config.ConfigurationException;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.boot.SpringApplication;

class StartupFailsClosedTest {

  @Test
  @DisplayName("R12: the application does not start when the secret is missing")
  void doesNotStartWithoutSecret() {
    assertThatThrownBy(
            () ->
                SpringApplication.run(
                    AcademicoApplication.class,
                    "--DB_HOST=127.0.0.1",
                    "--DB_PORT=1",
                    "--DB_NAME=academico",
                    "--DB_USER=academico",
                    "--DB_PASSWORD_FILE=/nonexistent",
                    "--server.port=0"))
        .isInstanceOf(ConfigurationException.class)
        .hasMessageContaining("DB_PASSWORD_FILE");
  }

  @Test
  @DisplayName("R12: the application does not start with a plain password, whatever the flags say")
  void doesNotStartWithPlainPassword() {
    assertThatThrownBy(
            () ->
                SpringApplication.run(
                    AcademicoApplication.class,
                    "--DB_HOST=127.0.0.1",
                    "--DB_PORT=1",
                    "--DB_NAME=academico",
                    "--DB_USER=academico",
                    "--DB_PASSWORD_FILE=",
                    "--DB_PASSWORD=plain-value",
                    "--ACADEMICO_ALLOW_PLAIN_DB_PASSWORD=true",
                    "--server.port=0"))
        .isInstanceOf(ConfigurationException.class)
        .hasMessageContaining("DB_PASSWORD_FILE");
  }

  @Test
  @DisplayName("R4: the web application does not start without the JWKS URL")
  void doesNotStartWithoutJwksUrl() {
    assertThatThrownBy(
            () ->
                SpringApplication.run(
                    AcademicoApplication.class,
                    "--DB_HOST=127.0.0.1",
                    "--DB_PORT=1",
                    "--DB_NAME=academico",
                    "--DB_USER=academico",
                    "--DB_PASSWORD_FILE=src/test/resources/fake-db-password",
                    "--BFF_JWKS_URL=",
                    "--server.port=0"))
        .hasStackTraceContaining("BFF_JWKS_URL");
  }
}
