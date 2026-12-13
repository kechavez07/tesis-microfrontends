package ec.edu.tesis.academico.config;

import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.springframework.boot.EnvironmentPostProcessor;
import org.springframework.boot.SpringApplication;
import org.springframework.core.env.ConfigurableEnvironment;
import org.springframework.core.env.MapPropertySource;

/** Validates the configuration before any bean is created or any port is opened. */
public class DatabaseEnvironmentPostProcessor implements EnvironmentPostProcessor {

  private static final List<String> VARIABLES =
      List.of(
          "DB_HOST",
          "DB_PORT",
          "DB_NAME",
          "DB_USER",
          "DB_PASSWORD_FILE",
          "DB_PASSWORD",
          "ACADEMICO_ALLOW_PLAIN_DB_PASSWORD");

  @Override
  public void postProcessEnvironment(
      ConfigurableEnvironment environment, SpringApplication application) {
    Map<String, String> values = new HashMap<>();
    for (String variable : VARIABLES) {
      String value = environment.getProperty(variable);
      if (value != null) {
        values.put(variable, value);
      }
    }

    DatabaseSettings settings = DatabaseSettings.load(values);

    environment
        .getPropertySources()
        .addFirst(
            new MapPropertySource(
                "academicoDatabase",
                Map.of(
                    "academico.db.url", settings.jdbcUrl(),
                    "academico.db.user", settings.user(),
                    "academico.db.password", settings.password())));
  }
}
