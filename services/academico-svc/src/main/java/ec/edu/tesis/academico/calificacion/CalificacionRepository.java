package ec.edu.tesis.academico.calificacion;

import ec.edu.tesis.academico.materia.Semestre;
import java.math.BigDecimal;
import java.util.Collection;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;

public interface CalificacionRepository extends JpaRepository<Calificacion, Calificacion.Clave> {

  @EntityGraph(attributePaths = "materia")
  List<Calificacion> findByEstudianteRefOrderByMateriaCodigo(UUID estudianteRef);

  @EntityGraph(attributePaths = "materia")
  List<Calificacion> findByEstudianteRefInAndMateriaSemestreOrderByMateriaCodigo(
      Collection<UUID> estudianteRefs, Semestre semestre);

  /** Atomic insert or replace: one grade per student and subject. */
  @Modifying
  @Query(
      value =
          "INSERT INTO calificacion (estudiante_ref, materia_id, nota, registrada_por)"
              + " VALUES (?1, ?2, ?3, ?4)"
              + " ON CONFLICT (estudiante_ref, materia_id) DO UPDATE SET nota = excluded.nota,"
              + " registrada_por = excluded.registrada_por, actualizada_en = now()",
      nativeQuery = true)
  void upsert(UUID estudianteRef, UUID materiaId, BigDecimal nota, UUID registradaPor);
}
