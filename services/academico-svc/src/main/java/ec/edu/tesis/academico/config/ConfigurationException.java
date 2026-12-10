package ec.edu.tesis.academico.config;

/** Startup configuration error. The message names the variable and never includes its value. */
public class ConfigurationException extends RuntimeException {

  public ConfigurationException(String message) {
    super(message);
  }
}
