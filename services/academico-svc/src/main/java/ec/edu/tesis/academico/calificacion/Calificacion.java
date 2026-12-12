package ec.edu.tesis.academico.calificacion;

import ec.edu.tesis.academico.materia.Materia;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.IdClass;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.Table;
import java.io.Serializable;
import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.util.UUID;

@Entity
@Table(name = "calificacion")
@IdClass(Calificacion.Clave.class)
public class Calificacion {

  public record Clave(UUID estudianteRef, UUID materia) implements Serializable {}

  @Id
  @Column(name = "estudiante_ref")
  private UUID estudianteRef;

  @Id
  @ManyToOne
  @JoinColumn(name = "materia_id")
  private Materia materia;

  private BigDecimal nota;

  @Column(name = "actualizada_en")
  private OffsetDateTime actualizadaEn;

  protected Calificacion() {}

  public UUID getEstudianteId() {
    return estudianteRef;
  }

  public Materia getMateria() {
    return materia;
  }

  public BigDecimal getNota() {
    return nota;
  }

  public OffsetDateTime getActualizadaEn() {
    return actualizadaEn;
  }
}
