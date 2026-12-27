package ec.edu.tesis.academico.materia;

import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;

public interface MateriaRepository extends JpaRepository<Materia, UUID> {

  List<Materia> findBySemestreOrderByCodigo(Semestre semestre);
}
