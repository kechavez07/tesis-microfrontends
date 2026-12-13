package ec.edu.tesis.academico.config;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.Path;
import java.util.Map;

/** Database configuration that fails closed (R12): every value is mandatory, none has a default. */
public record DatabaseSettings(String jdbcUrl, String user, String password) {

  public static DatabaseSettings load(Map<String, String> env) {
    String host = require(env, "DB_HOST");
    String port = require(env, "DB_PORT");
    String name = require(env, "DB_NAME");
    String user = require(env, "DB_USER");
    return new DatabaseSettings(
        "jdbc:postgresql://%s:%s/%s".formatted(host, port, name), user, readPassword(env));
  }

  private static String readPassword(Map<String, String> env) {
    // Only the Dockerfile test stage sets this flag: CI passes the password in clear text there.
    boolean plainAllowed = "true".equals(env.get("ACADEMICO_ALLOW_PLAIN_DB_PASSWORD"));
    String plain = env.get("DB_PASSWORD");
    if (plainAllowed && isBlank(env.get("DB_PASSWORD_FILE")) && !isBlank(plain)) {
      return plain;
    }

    String file = require(env, "DB_PASSWORD_FILE");
    String content;
    try {
      content = Files.readString(Path.of(file)).strip();
    } catch (IOException | InvalidPathException e) {
      throw new ConfigurationException("DB_PASSWORD_FILE points to a file that cannot be read");
    }
    if (content.isEmpty()) {
      throw new ConfigurationException("DB_PASSWORD_FILE points to an empty file");
    }
    return content;
  }

  private static String require(Map<String, String> env, String variable) {
    String value = env.get(variable);
    if (isBlank(value)) {
      throw new ConfigurationException("Missing required environment variable " + variable);
    }
    return value;
  }

  private static boolean isBlank(String value) {
    return value == null || value.isBlank();
  }

  @Override
  public String toString() {
    return "DatabaseSettings[redacted]";
  }
}
