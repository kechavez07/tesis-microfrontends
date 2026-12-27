package ec.edu.tesis.academico.calificacion;

import ec.edu.tesis.academico.graphql.InvalidInputException;
import org.springframework.graphql.data.method.annotation.Argument;
import org.springframework.graphql.data.method.annotation.MutationMapping;
import org.springframework.graphql.data.method.annotation.QueryMapping;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.stereotype.Controller;

@Controller
class DocenteController {

  record EntradaCalificacion(String estudianteId, String materiaId, double nota) {}

  private static final int MAX_PAGE_SIZE = 100;

  private final DocenteService docente;

  DocenteController(DocenteService docente) {
    this.docente = docente;
  }

  @QueryMapping
  @PreAuthorize("hasRole('DOCENTE')")
  DocenteService.PaginaEstudiantes estudiantesDeMiSemestre(
      @Argument Integer limite, @Argument Integer desplazamiento, JwtAuthenticationToken caller) {
    // The schema has defaults, but both arguments accept an explicit null.
    if (limite == null
        || limite < 1
        || limite > MAX_PAGE_SIZE
        || desplazamiento == null
        || desplazamiento < 0) {
      throw new InvalidInputException("pagination out of range");
    }
    return docente.estudiantes(caller, limite, desplazamiento);
  }

  @MutationMapping
  @PreAuthorize("hasRole('DOCENTE')")
  Calificacion registrarCalificacion(
      @Argument EntradaCalificacion entrada, JwtAuthenticationToken caller) {
    return docente.registrar(caller, entrada.estudianteId(), entrada.materiaId(), entrada.nota());
  }
}
