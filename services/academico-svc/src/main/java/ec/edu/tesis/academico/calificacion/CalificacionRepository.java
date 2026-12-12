package ec.edu.tesis.academico.calificacion;

import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;

public interface CalificacionRepository extends JpaRepository<Calificacion, Calificacion.Clave> {

  @EntityGraph(attributePaths = "materia")
  List<Calificacion> findByEstudianteRefOrderByMateriaCodigo(UUID estudianteRef);
}
