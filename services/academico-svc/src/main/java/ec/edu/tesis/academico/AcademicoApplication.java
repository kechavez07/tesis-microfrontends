package ec.edu.tesis.academico;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.core.env.Profiles;

@SpringBootApplication
public class AcademicoApplication {

  public static void main(String[] args) {
    ConfigurableApplicationContext context =
        SpringApplication.run(AcademicoApplication.class, args);
    if (context.getEnvironment().acceptsProfiles(Profiles.of("migrate"))) {
      System.exit(SpringApplication.exit(context));
    }
  }
}
