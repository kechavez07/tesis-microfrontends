package ec.edu.tesis.academico.calificacion;

import ec.edu.tesis.academico.asignacion.AsignacionPropia;
import ec.edu.tesis.academico.asignacion.AsignacionRepository;
import ec.edu.tesis.academico.asignacion.AsignacionSemestre;
import ec.edu.tesis.academico.asignacion.Perfil;
import ec.edu.tesis.academico.graphql.InvalidInputException;
import ec.edu.tesis.academico.materia.MateriaRepository;
import ec.edu.tesis.academico.materia.Semestre;
import java.math.BigDecimal;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.stream.Collectors;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** What a teacher can see and write: only their own semester (R4). */
@Service
class DocenteService {

  record EstudianteDelSemestre(UUID id, String nombre, List<Calificacion> calificaciones) {}

  record PaginaEstudiantes(List<EstudianteDelSemestre> elementos, int total) {}

  private static final BigDecimal MAX_GRADE = BigDecimal.TEN;

  private final AsignacionPropia asignacionPropia;
  private final AsignacionRepository asignaciones;
  private final MateriaRepository materias;
  private final CalificacionRepository calificaciones;

  DocenteService(
      AsignacionPropia asignacionPropia,
      AsignacionRepository asignaciones,
      MateriaRepository materias,
      CalificacionRepository calificaciones) {
    this.asignacionPropia = asignacionPropia;
    this.asignaciones = asignaciones;
    this.materias = materias;
    this.calificaciones = calificaciones;
  }

  /** Empty when the caller is not assigned to a semester as a teacher (ACA-004). */
  @Transactional(readOnly = true)
  PaginaEstudiantes estudiantes(JwtAuthenticationToken caller, int limit, int offset) {
    var semester = semesterTaughtBy(caller);
    if (semester.isEmpty()) {
      return new PaginaEstudiantes(List.of(), 0);
    }
    var page = asignaciones.findPage(Perfil.ESTUDIANTE, semester.get(), limit, offset);
    var grades =
        calificaciones
            .findByEstudianteRefInAndMateriaSemestreOrderByMateriaCodigo(
                page.stream().map(AsignacionSemestre::getUsuarioRef).toList(), semester.get())
            .stream()
            .collect(Collectors.groupingBy(Calificacion::getEstudianteId));
    var students =
        page.stream()
            .map(
                a ->
                    new EstudianteDelSemestre(
                        a.getUsuarioRef(),
                        a.getNombre(),
                        grades.getOrDefault(a.getUsuarioRef(), List.of())))
            .toList();
    return new PaginaEstudiantes(
        students, asignaciones.countByPerfilAndSemestre(Perfil.ESTUDIANTE, semester.get()));
  }

  /**
   * Every ownership failure is the same AccessDeniedException, whether the target is foreign or
   * does not exist. The grade is validated only after them (ACA-008, ACA-009, ACA-012).
   */
  @Transactional
  Calificacion registrar(
      JwtAuthenticationToken caller, String studentId, String subjectId, double grade) {
    var semester = semesterTaughtBy(caller).orElseThrow(DocenteService::denied);
    var student =
        asignaciones
            .findById(uuid(studentId))
            .filter(a -> a.getPerfil() == Perfil.ESTUDIANTE && a.getSemestre() == semester)
            .orElseThrow(DocenteService::denied)
            .getUsuarioRef();
    var subject =
        materias
            .findById(uuid(subjectId))
            .filter(m -> m.getSemestre() == semester)
            .orElseThrow(DocenteService::denied)
            .getId();

    var value = BigDecimal.valueOf(grade);
    if (value.signum() < 0
        || value.compareTo(MAX_GRADE) > 0
        || value.stripTrailingZeros().scale() > 2) {
      throw new InvalidInputException("grade out of range");
    }

    calificaciones.upsert(student, subject, value, UUID.fromString(caller.getToken().getSubject()));
    return calificaciones.findById(new Calificacion.Clave(student, subject)).orElseThrow();
  }

  private Optional<Semestre> semesterTaughtBy(JwtAuthenticationToken caller) {
    return asignacionPropia
        .de(caller)
        .filter(a -> a.getPerfil() == Perfil.DOCENTE)
        .map(AsignacionSemestre::getSemestre);
  }

  private static UUID uuid(String id) {
    try {
      return UUID.fromString(id);
    } catch (IllegalArgumentException e) {
      throw denied();
    }
  }

  private static AccessDeniedException denied() {
    return new AccessDeniedException("Not allowed");
  }
}
