package ec.edu.tesis.academico.graphql;

import graphql.GraphQLContext;
import graphql.execution.CoercedVariables;
import graphql.language.Value;
import graphql.schema.Coercing;
import graphql.schema.CoercingParseLiteralException;
import graphql.schema.CoercingParseValueException;
import graphql.schema.CoercingSerializeException;
import graphql.schema.GraphQLScalarType;
import java.time.OffsetDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.graphql.execution.RuntimeWiringConfigurer;

/** FechaHora: RFC 3339 with offset. Output only: no operation of the contract receives it. */
@Configuration
class FechaHoraScalar {

  private static final Coercing<OffsetDateTime, String> OUTPUT_ONLY =
      new Coercing<>() {
        @Override
        public String serialize(Object value, GraphQLContext context, Locale locale) {
          if (value instanceof OffsetDateTime date) {
            return DateTimeFormatter.ISO_OFFSET_DATE_TIME.format(date);
          }
          throw new CoercingSerializeException("Not a date and time");
        }

        @Override
        public OffsetDateTime parseValue(Object input, GraphQLContext context, Locale locale) {
          throw new CoercingParseValueException("FechaHora is not an input");
        }

        @Override
        public OffsetDateTime parseLiteral(
            Value<?> input, CoercedVariables variables, GraphQLContext context, Locale locale) {
          throw new CoercingParseLiteralException("FechaHora is not an input");
        }
      };

  @Bean
  RuntimeWiringConfigurer fechaHoraWiring() {
    var scalar = GraphQLScalarType.newScalar().name("FechaHora").coercing(OUTPUT_ONLY).build();
    return wiring -> wiring.scalar(scalar);
  }
}
