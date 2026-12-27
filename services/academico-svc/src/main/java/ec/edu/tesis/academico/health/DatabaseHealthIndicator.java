package ec.edu.tesis.academico.health;

import java.sql.Connection;
import java.sql.SQLException;
import javax.sql.DataSource;
import org.springframework.boot.health.contributor.Health;
import org.springframework.boot.health.contributor.HealthIndicator;
import org.springframework.stereotype.Component;

/** Pings the database and reports only "ok" or "error", never the cause (R14). */
@Component
public class DatabaseHealthIndicator implements HealthIndicator {

  private static final int TIMEOUT_SECONDS = 2;

  private final DataSource dataSource;

  public DatabaseHealthIndicator(DataSource dataSource) {
    this.dataSource = dataSource;
  }

  @Override
  public Health health() {
    try (Connection connection = dataSource.getConnection()) {
      return status(connection.isValid(TIMEOUT_SECONDS) ? "ok" : "error");
    } catch (SQLException e) {
      return status("error");
    }
  }

  private static Health status(String code) {
    return Health.status(code).build();
  }
}
