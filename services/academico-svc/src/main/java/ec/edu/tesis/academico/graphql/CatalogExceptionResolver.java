package ec.edu.tesis.academico.graphql;

import graphql.GraphQLError;
import graphql.schema.DataFetchingEnvironment;
import java.util.Arrays;
import java.util.stream.Collectors;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.graphql.execution.DataFetcherExceptionResolverAdapter;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Component;

@Component
@Order(Ordered.HIGHEST_PRECEDENCE)
class CatalogExceptionResolver extends DataFetcherExceptionResolverAdapter {

  private static final Logger log = LoggerFactory.getLogger(CatalogExceptionResolver.class);

  @Override
  protected GraphQLError resolveToSingleError(Throwable failure, DataFetchingEnvironment env) {
    var path = env.getExecutionStepInfo().getPath().toList();
    if (failure instanceof AccessDeniedException) {
      log.warn("event=access_denied field={}", env.getField().getName());
      return new CatalogError(ErrorCode.FORBIDDEN, path);
    }
    if (failure instanceof InvalidInputException) {
      log.warn("event=invalid_input field={}", env.getField().getName());
      return new CatalogError(ErrorCode.BAD_USER_INPUT, path);
    }
    // Class and frames only: exception messages may carry variables or personal data (R11).
    log.error("event=resolver_failed trace={}", trace(failure));
    return new CatalogError(ErrorCode.INTERNAL_SERVER_ERROR, path);
  }

  private static String trace(Throwable failure) {
    var trace = new StringBuilder();
    for (var cause = failure; cause != null; cause = cause.getCause()) {
      trace
          .append(cause.getClass().getName())
          .append(": ")
          .append(
              Arrays.stream(cause.getStackTrace())
                  .limit(30)
                  .map(StackTraceElement::toString)
                  .collect(Collectors.joining(" | ")))
          .append(' ');
    }
    return trace.toString();
  }
}
