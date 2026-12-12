package ec.edu.tesis.academico.graphql;

import org.springframework.graphql.execution.ErrorType;

/** The academico codes of contracts/graphql/errores.json, with their fixed messages (R14). */
public enum ErrorCode {
  BAD_USER_INPUT("Solicitud no válida", ErrorType.BAD_REQUEST),
  FORBIDDEN("Operación no permitida", ErrorType.FORBIDDEN),
  INTERNAL_SERVER_ERROR("Error interno", ErrorType.INTERNAL_ERROR);

  private final String message;

  private final ErrorType type;

  ErrorCode(String message, ErrorType type) {
    this.message = message;
    this.type = type;
  }

  /** Used by Spring's observability only; it is never serialized. */
  ErrorType type() {
    return type;
  }

  public String message() {
    return message;
  }
}
