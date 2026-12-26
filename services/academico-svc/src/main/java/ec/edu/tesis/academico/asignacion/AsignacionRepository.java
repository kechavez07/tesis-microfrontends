package ec.edu.tesis.academico.asignacion;

import ec.edu.tesis.academico.materia.Semestre;
import java.util.List;
import java.util.UUID;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.transaction.annotation.Transactional;

public interface AsignacionRepository extends JpaRepository<AsignacionSemestre, UUID> {

  @Query(
      "select a from AsignacionSemestre a where a.perfil = ?1 and a.semestre = ?2"
          + " order by a.nombre, a.usuarioRef limit ?3 offset ?4")
  List<AsignacionSemestre> findPage(Perfil perfil, Semestre semestre, int limit, int offset);

  int countByPerfilAndSemestre(Perfil perfil, Semestre semestre);

  /** Atomic create or replace, so that repeating the call is safe (ACA-010). */
  @Modifying
  @Transactional
  @Query(
      value =
          "INSERT INTO asignacion_semestre (usuario_ref, perfil, semestre, nombre)"
              + " VALUES (?1, ?2, ?3, ?4)"
              + " ON CONFLICT (usuario_ref) DO UPDATE SET perfil = excluded.perfil,"
              + " semestre = excluded.semestre, nombre = excluded.nombre, actualizada_en = now()",
      nativeQuery = true)
  void upsert(UUID usuarioRef, String perfil, String semestre, String nombre);
}
