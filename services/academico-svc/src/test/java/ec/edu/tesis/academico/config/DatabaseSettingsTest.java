package ec.edu.tesis.academico.config;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

class DatabaseSettingsTest {

  @TempDir Path dir;

  private final Map<String, String> env = new HashMap<>();

  @BeforeEach
  void completeEnvironment() throws IOException {
    Path secret = Files.writeString(dir.resolve("db_password"), "s3cr3t-value\n");
    env.put("DB_HOST", "academico-db");
    env.put("DB_PORT", "5432");
    env.put("DB_NAME", "academico");
    env.put("DB_USER", "academico");
    env.put("DB_PASSWORD_FILE", secret.toString());
  }

  @Test
  @DisplayName("R12: reads the password from the file named by DB_PASSWORD_FILE")
  void readsPasswordFromFile() {
    DatabaseSettings settings = DatabaseSettings.load(env);

    assertThat(settings.password()).isEqualTo("s3cr3t-value");
    assertThat(settings.jdbcUrl()).isEqualTo("jdbc:postgresql://academico-db:5432/academico");
    assertThat(settings.user()).isEqualTo("academico");
  }

  @ParameterizedTest
  @ValueSource(strings = {"DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD_FILE"})
  @DisplayName("R12: fails naming the variable when it is missing")
  void failsWhenVariableIsMissing(String variable) {
    env.remove(variable);

    assertThatThrownBy(() -> DatabaseSettings.load(env))
        .isInstanceOf(ConfigurationException.class)
        .hasMessageContaining(variable);
  }

  @ParameterizedTest
  @ValueSource(strings = {"DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD_FILE"})
  @DisplayName("R12: fails naming the variable when it is blank")
  void failsWhenVariableIsBlank(String variable) {
    env.put(variable, "  ");

    assertThatThrownBy(() -> DatabaseSettings.load(env))
        .isInstanceOf(ConfigurationException.class)
        .hasMessageContaining(variable);
  }

  @Test
  @DisplayName("R12: fails when the secret file does not exist")
  void failsWhenSecretFileDoesNotExist() {
    env.put("DB_PASSWORD_FILE", dir.resolve("absent").toString());

    assertThatThrownBy(() -> DatabaseSettings.load(env))
        .isInstanceOf(ConfigurationException.class)
        .hasMessageContaining("DB_PASSWORD_FILE");
  }

  @Test
  @DisplayName("R12: fails when the secret file is empty")
  void failsWhenSecretFileIsEmpty() throws IOException {
    env.put("DB_PASSWORD_FILE", Files.writeString(dir.resolve("empty"), "\n").toString());

    assertThatThrownBy(() -> DatabaseSettings.load(env))
        .isInstanceOf(ConfigurationException.class)
        .hasMessageContaining("DB_PASSWORD_FILE");
  }

  @Test
  @DisplayName("R12: rejects a plain DB_PASSWORD without the secret file")
  void rejectsPlainPassword() {
    env.remove("DB_PASSWORD_FILE");
    env.put("DB_PASSWORD", "plain-value");

    assertThatThrownBy(() -> DatabaseSettings.load(env))
        .isInstanceOf(ConfigurationException.class)
        .hasMessageContaining("DB_PASSWORD_FILE")
        .hasMessageNotContaining("plain-value");
  }

  @Test
  @DisplayName("R12: no flag turns a plain DB_PASSWORD into a valid secret")
  void ignoresFlagAllowingPlainPassword() {
    env.remove("DB_PASSWORD_FILE");
    env.put("DB_PASSWORD", "plain-value");
    env.put("ACADEMICO_ALLOW_PLAIN_DB_PASSWORD", "true");

    assertThatThrownBy(() -> DatabaseSettings.load(env))
        .isInstanceOf(ConfigurationException.class)
        .hasMessageContaining("DB_PASSWORD_FILE")
        .hasMessageNotContaining("plain-value");
  }

  @Test
  @DisplayName("R11: the text form never exposes the password")
  void textFormHidesPassword() {
    assertThat(DatabaseSettings.load(env).toString()).doesNotContain("s3cr3t-value");
  }
}
