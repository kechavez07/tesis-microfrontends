package ec.edu.tesis.academico.graphql;

/** An argument outside what the contract allows; answered as BAD_USER_INPUT. */
public class InvalidInputException extends RuntimeException {

  public InvalidInputException(String reason) {
    super(reason);
  }
}
