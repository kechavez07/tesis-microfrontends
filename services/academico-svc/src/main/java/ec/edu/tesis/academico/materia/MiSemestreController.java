package ec.edu.tesis.academico.materia;

import ec.edu.tesis.academico.asignacion.AsignacionPropia;
import java.util.List;
import org.springframework.graphql.data.method.annotation.QueryMapping;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.stereotype.Controller;

@Controller
class MiSemestreController {

  record MiSemestre(Semestre semestre, List<Materia> materias) {}

  private final AsignacionPropia asignacionPropia;
  private final MateriaRepository materias;

  MiSemestreController(AsignacionPropia asignacionPropia, MateriaRepository materias) {
    this.asignacionPropia = asignacionPropia;
    this.materias = materias;
  }

  @QueryMapping
  @PreAuthorize("hasAnyRole('ESTUDIANTE', 'DOCENTE')")
  MiSemestre miSemestre(JwtAuthenticationToken caller) {
    return asignacionPropia
        .de(caller)
        .map(
            a ->
                new MiSemestre(
                    a.getSemestre(), materias.findBySemestreOrderByCodigo(a.getSemestre())))
        .orElse(null);
  }
}
