package ec.edu.tesis.academico.asignacion;

import ec.edu.tesis.academico.graphql.InvalidInputException;
import ec.edu.tesis.academico.materia.Semestre;
import java.util.List;
import java.util.UUID;
import org.springframework.graphql.data.method.annotation.Argument;
import org.springframework.graphql.data.method.annotation.MutationMapping;
import org.springframework.graphql.data.method.annotation.QueryMapping;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.stereotype.Controller;

/**
 * Semester assignments, only for the administrator. Users are logical UUIDs of auth-svc, which is
 * never queried (R10, ADR-0020). Authorization runs before any argument is validated.
 */
@Controller
class AsignacionController {

  record EntradaAsignacion(String usuarioId, Perfil perfil, Semestre semestre, String nombre) {}

  private static final int MAX_IDS = 100;
  private static final int MAX_NAME_LENGTH = 150;

  private final AsignacionRepository asignaciones;

  AsignacionController(AsignacionRepository asignaciones) {
    this.asignaciones = asignaciones;
  }

  @QueryMapping
  @PreAuthorize("hasRole('ADMIN')")
  List<AsignacionSemestre> asignaciones(@Argument List<String> usuarioIds) {
    if (usuarioIds.isEmpty() || usuarioIds.size() > MAX_IDS) {
      throw new InvalidInputException("number of identifiers out of range");
    }
    return asignaciones.findAllById(usuarioIds.stream().map(AsignacionController::uuid).toList());
  }

  @MutationMapping
  @PreAuthorize("hasRole('ADMIN')")
  AsignacionSemestre asignarSemestre(@Argument EntradaAsignacion entrada) {
    var user = uuid(entrada.usuarioId());
    var name = entrada.nombre();
    // Code points, as VARCHAR(150) counts them.
    var length = name.codePointCount(0, name.length());
    if (length < 1 || length > MAX_NAME_LENGTH) {
      throw new InvalidInputException("name length out of range");
    }
    asignaciones.upsert(user, entrada.perfil().name(), entrada.semestre().name(), name);
    return new AsignacionSemestre(user, entrada.perfil(), entrada.semestre(), name);
  }

  /** Idempotent: true also when there was nothing to remove. Grades are kept. */
  @MutationMapping
  @PreAuthorize("hasRole('ADMIN')")
  boolean retirarAsignacion(@Argument String usuarioId) {
    asignaciones.deleteById(uuid(usuarioId));
    return true;
  }

  private static UUID uuid(String id) {
    try {
      return UUID.fromString(id);
    } catch (IllegalArgumentException e) {
      throw new InvalidInputException("identifier is not a UUID");
    }
  }
}
