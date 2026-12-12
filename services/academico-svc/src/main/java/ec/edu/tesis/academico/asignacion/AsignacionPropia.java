package ec.edu.tesis.academico.asignacion;

import java.util.Optional;
import java.util.UUID;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.stereotype.Component;

/** The semester of the caller, identified only by the token's sub. */
@Component
public class AsignacionPropia {

  private final AsignacionRepository asignaciones;

  AsignacionPropia(AsignacionRepository asignaciones) {
    this.asignaciones = asignaciones;
  }

  /** Empty when there is no assignment or its perfil is not one of the token's roles (ACA-004). */
  public Optional<AsignacionSemestre> de(JwtAuthenticationToken caller) {
    return asignaciones
        .findById(UUID.fromString(caller.getToken().getSubject()))
        .filter(
            a ->
                caller.getAuthorities().stream()
                    .anyMatch(g -> ("ROLE_" + a.getPerfil()).equals(g.getAuthority())));
  }
}
