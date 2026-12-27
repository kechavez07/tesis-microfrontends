package ec.edu.tesis.academico.asignacion;

import ec.edu.tesis.academico.materia.Semestre;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.util.UUID;

@Entity
@Table(name = "asignacion_semestre")
public class AsignacionSemestre {

  @Id
  @Column(name = "usuario_ref")
  private UUID usuarioRef;

  @Enumerated(EnumType.STRING)
  private Perfil perfil;

  @Enumerated(EnumType.STRING)
  private Semestre semestre;

  protected AsignacionSemestre() {}

  AsignacionSemestre(UUID usuarioRef, Perfil perfil, Semestre semestre, String nombre) {
    this.usuarioRef = usuarioRef;
    this.perfil = perfil;
    this.semestre = semestre;
    this.nombre = nombre;
  }

  private String nombre;

  public UUID getUsuarioId() {
    return usuarioRef;
  }

  public String getNombre() {
    return nombre;
  }

  public Perfil getPerfil() {
    return perfil;
  }

  public Semestre getSemestre() {
    return semestre;
  }
}
