package ec.edu.tesis.academico.calificacion;

import ec.edu.tesis.academico.asignacion.AsignacionPropia;
import java.util.List;
import java.util.UUID;
import org.springframework.graphql.data.method.annotation.QueryMapping;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.stereotype.Controller;

@Controller
class MisCalificacionesController {

  private final AsignacionPropia asignacionPropia;
  private final CalificacionRepository calificaciones;

  MisCalificacionesController(
      AsignacionPropia asignacionPropia, CalificacionRepository calificaciones) {
    this.asignacionPropia = asignacionPropia;
    this.calificaciones = calificaciones;
  }

  /** Every grade of the caller, from any semester, and only theirs (ACA-007). */
  @QueryMapping
  @PreAuthorize("hasRole('ESTUDIANTE')")
  List<Calificacion> misCalificaciones(JwtAuthenticationToken caller) {
    if (asignacionPropia.de(caller).isEmpty()) {
      return List.of();
    }
    return calificaciones.findByEstudianteRefOrderByMateriaCodigo(
        UUID.fromString(caller.getToken().getSubject()));
  }
}
