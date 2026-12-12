package ec.edu.tesis.academico.asignacion;

import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface AsignacionRepository extends JpaRepository<AsignacionSemestre, UUID> {}
