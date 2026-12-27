package ec.edu.tesis.academico.graphql;

import graphql.ErrorClassification;
import graphql.GraphQLError;
import graphql.language.SourceLocation;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Only message, path and extensions.code (ADR-0023): no locations and no classification. */
record CatalogError(ErrorCode code, List<Object> path) implements GraphQLError {

  @Override
  public String getMessage() {
    return code.message();
  }

  @Override
  public List<SourceLocation> getLocations() {
    return null;
  }

  @Override
  public ErrorClassification getErrorType() {
    return code.type();
  }

  @Override
  public List<Object> getPath() {
    return path;
  }

  @Override
  public Map<String, Object> getExtensions() {
    return Map.of("code", code.name());
  }

  @Override
  public Map<String, Object> toSpecification() {
    var specification = new LinkedHashMap<String, Object>();
    specification.put("message", getMessage());
    if (path != null) {
      specification.put("path", path);
    }
    specification.put("extensions", getExtensions());
    return specification;
  }
}
