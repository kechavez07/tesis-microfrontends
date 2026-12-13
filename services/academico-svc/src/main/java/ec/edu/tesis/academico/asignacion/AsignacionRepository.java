package ec.edu.tesis.academico.asignacion;

import ec.edu.tesis.academico.materia.Semestre;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;

public interface AsignacionRepository extends JpaRepository<AsignacionSemestre, UUID> {

  @Query(
      "select a from AsignacionSemestre a where a.perfil = ?1 and a.semestre = ?2"
          + " order by a.nombre, a.usuarioRef limit ?3 offset ?4")
  List<AsignacionSemestre> findPage(Perfil perfil, Semestre semestre, int limit, int offset);

  int countByPerfilAndSemestre(Perfil perfil, Semestre semestre);
}
