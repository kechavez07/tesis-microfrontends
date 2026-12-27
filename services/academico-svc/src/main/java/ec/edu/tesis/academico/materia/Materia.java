package ec.edu.tesis.academico.materia;

import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.util.UUID;

@Entity
@Table(name = "materia")
public class Materia {

  @Id private UUID id;
  private String codigo;
  private String nombre;

  @Enumerated(EnumType.STRING)
  private Semestre semestre;

  protected Materia() {}

  public UUID getId() {
    return id;
  }

  public String getCodigo() {
    return codigo;
  }

  public String getNombre() {
    return nombre;
  }

  public Semestre getSemestre() {
    return semestre;
  }
}
