package ec.edu.tesis.academico.web;

import static org.assertj.core.api.Assertions.assertThat;

import jakarta.servlet.FilterChain;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.NullSource;
import org.junit.jupiter.params.provider.ValueSource;
import org.slf4j.MDC;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

class CorrelationIdFilterTest {

  private String correlationIdSeenWith(String header) throws Exception {
    var request = new MockHttpServletRequest();
    if (header != null) {
      request.addHeader("X-Request-Id", header);
    }
    var seen = new AtomicReference<String>();
    FilterChain chain = (req, res) -> seen.set(MDC.get("correlation_id"));

    new CorrelationIdFilter().doFilter(request, new MockHttpServletResponse(), chain);

    return seen.get();
  }

  @Test
  @DisplayName("R11: takes correlation_id from X-Request-Id")
  void takesHeader() throws Exception {
    assertThat(correlationIdSeenWith("abc-123")).isEqualTo("abc-123");
  }

  @ParameterizedTest
  @NullSource
  @ValueSource(strings = {"", "with space", "line\nbreak"})
  @DisplayName("R11: generates correlation_id when the header is missing or unsafe")
  void generatesWhenMissingOrUnsafe(String header) throws Exception {
    assertThat(correlationIdSeenWith(header)).matches("[0-9a-f-]{36}");
  }

  @Test
  @DisplayName("R11: does not leak correlation_id to the next request")
  void clearsAfterRequest() throws Exception {
    correlationIdSeenWith("abc-123");

    assertThat(MDC.get("correlation_id")).isNull();
  }
}
