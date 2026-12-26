package ec.edu.tesis.academico.graphql;

import graphql.GraphQLError;
import java.util.List;
import org.springframework.graphql.server.WebGraphQlInterceptor;
import org.springframework.graphql.server.WebGraphQlRequest;
import org.springframework.graphql.server.WebGraphQlResponse;
import org.springframework.stereotype.Component;
import reactor.core.publisher.Mono;

/**
 * Normalizes the errors that no resolver produced: invalid documents, variables or introspection
 * (no data), and engine failures during execution.
 */
@Component
class CatalogInterceptor implements WebGraphQlInterceptor {

  @Override
  public Mono<WebGraphQlResponse> intercept(WebGraphQlRequest request, Chain chain) {
    return chain.next(request).map(CatalogInterceptor::normalize);
  }

  private static WebGraphQlResponse normalize(WebGraphQlResponse response) {
    var result = response.getExecutionResult();
    if (result.getErrors().isEmpty()) {
      return response;
    }
    var fallback =
        result.isDataPresent() ? ErrorCode.INTERNAL_SERVER_ERROR : ErrorCode.BAD_USER_INPUT;
    List<GraphQLError> errors =
        result.getErrors().stream()
            .map(e -> e instanceof CatalogError ? e : new CatalogError(fallback, null))
            .toList();
    return response.transform(builder -> builder.errors(errors));
  }
}
