import { test, expect } from '../support/fixtures';

// Pruebas de aceptación de la capacidad "academico".
// Fuente: openspec/specs/academico/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('academico', () => {
  test.fixme('[ACA-001] El estudiante ve las materias de su semestre', async ({ page, request }) => {
    // GIVEN el estudiante semilla `estudiante.primero.a` asignado a `PRIMERO`
    // WHEN abre `/academico` y la pantalla ejecuta `miSemestre`
    // THEN ve «Primer semestre» y exactamente las cuatro materias de `PRIMERO`
    // AND no ve ninguna materia de `SEGUNDO`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[ACA-002] El estudiante ve sus calificaciones', async ({ page, request }) => {
    // GIVEN el estudiante semilla `estudiante.primero.a` con dos notas iniciales
    // WHEN abre «Mis calificaciones», que ejecuta `misCalificaciones`
    // THEN ve sus dos notas con su materia
    // AND todas las `Calificacion` de la respuesta tienen `estudianteId` igual a su propio `usuario.id`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[ACA-003] El docente ve a los estudiantes de su semestre', async ({ page, request }) => {
    // GIVEN el docente semilla `docente.primero` asignado a `PRIMERO`
    // WHEN abre `/academico`, que ejecuta `estudiantesDeMiSemestre`
    // THEN ve exactamente a los estudiantes semilla asignados a `PRIMERO`, con sus notas de materias de `PRIMERO`
    // AND no ve a ningún estudiante asignado a `SEGUNDO`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[ACA-005] El docente registra y después edita una nota', async ({ page, request }) => {
    // GIVEN el docente semilla `docente.primero` y el estudiante `estudiante.primero.b` sin nota en la materia `S1-CALC1`
    // WHEN registra 7.5 en esa materia y después la cambia a 8.25
    // THEN el estudiante ve una sola nota en `S1-CALC1`, con valor 8.25
    // AND `actualizadaEn` de esa nota es posterior a la del registro inicial
    expect(true).toBe(false); // reemplazar por la verificación real
  });
});
