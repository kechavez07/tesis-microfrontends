import type { Page } from '@playwright/test';
import { test, expect } from '../support/fixtures';
import { email, signIn } from '../support/session';

// Pruebas de aceptación de la capacidad "academico".
// Fuente: openspec/specs/academico/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

const FIRST_SEMESTER = ['Programación I', 'Cálculo I', 'Matemática Discreta', 'Comunicación Oral y Escrita'];
const SECOND_SEMESTER = ['Programación II', 'Cálculo II', 'Estructuras de Datos', 'Física I'];
const GRADES = '{ misCalificaciones { estudianteId nota actualizadaEn materia { codigo nombre } } }';

/** Waits for the response to the screen's own `operation`. */
const responseOf = (page: Page, operation: string) =>
  page.waitForResponse(
    (response) =>
      response.url().endsWith('/graphql/academico') &&
      (response.request().postData() ?? '').includes(operation),
  );

test.describe('academico', () => {
  test('[ACA-001] El estudiante ve las materias de su semestre', async ({ playwright, browser, baseURL }) => {
    // GIVEN el estudiante semilla `estudiante.primero.a` asignado a `PRIMERO`
    const student = await signIn(playwright, browser, baseURL!, email('estudiante.primero.a'));
    const page = await student.page(browser);

    // WHEN abre `/academico` y la pantalla ejecuta `miSemestre`
    const operation = responseOf(page, 'miSemestre');
    await page.goto('/academico');
    await operation;

    // THEN ve «Primer semestre» y exactamente las cuatro materias de `PRIMERO`
    await expect(page.getByText('Primer semestre')).toBeVisible();
    // Each item reads "<code> <name>".
    const subjects = page.getByRole('listitem').filter({ hasText: /^S[12]-/ });
    await expect(subjects).toHaveCount(FIRST_SEMESTER.length);
    for (const subject of FIRST_SEMESTER) {
      await expect(subjects.filter({ hasText: subject })).toHaveCount(1);
    }
    const { data } = await student.graphql('academico', '{ miSemestre { materias { nombre } } }');
    expect(data.miSemestre.materias.map((m: { nombre: string }) => m.nombre).sort())
      .toEqual([...FIRST_SEMESTER].sort());

    // AND no ve ninguna materia de `SEGUNDO`
    for (const subject of SECOND_SEMESTER) {
      await expect(page.getByText(subject)).toHaveCount(0);
    }
  });

  test('[ACA-002] El estudiante ve sus calificaciones', async ({ playwright, browser, baseURL }) => {
    // GIVEN el estudiante semilla `estudiante.primero.a` con dos notas iniciales
    const student = await signIn(playwright, browser, baseURL!, email('estudiante.primero.a'));
    const page = await student.page(browser);

    // WHEN abre «Mis calificaciones», que ejecuta `misCalificaciones`
    const operation = responseOf(page, 'misCalificaciones');
    await page.goto('/academico');
    await page.getByText('Mis calificaciones').first().click();
    const { data } = await (await operation).json();

    // THEN ve sus dos notas con su materia
    for (const [subject, grade] of [['Programación I', /^8[.,]50?$/], ['Matemática Discreta', /^7([.,]00?)?$/]] as const) {
      const row = page.getByRole('row').filter({ has: page.getByRole('rowheader', { name: subject, exact: true }) });
      await expect(row.getByRole('cell').last()).toHaveText(grade);
    }
    expect(data.misCalificaciones).toHaveLength(2);

    // AND todas las `Calificacion` de la respuesta tienen `estudianteId` igual a su propio `usuario.id`
    // The screen may not select `estudianteId`, so the same operation is asked for it.
    const own = await student.graphql('academico', GRADES);
    expect(own.data.misCalificaciones.map((g: { estudianteId: string }) => g.estudianteId))
      .toEqual([student.usuarioId, student.usuarioId]);
  });

  test('[ACA-003] El docente ve a los estudiantes de su semestre', async ({ playwright, browser, baseURL }) => {
    // GIVEN el docente semilla `docente.primero` asignado a `PRIMERO`
    const teacher = await signIn(playwright, browser, baseURL!, email('docente.primero'));
    const page = await teacher.page(browser);

    // WHEN abre `/academico`, que ejecuta `estudiantesDeMiSemestre`
    const operation = responseOf(page, 'estudiantesDeMiSemestre');
    await page.goto('/academico');
    await operation;

    // THEN ve exactamente a los estudiantes semilla asignados a `PRIMERO`, con sus notas de materias de `PRIMERO`
    const students = ['Estudiante Primero A', 'Estudiante Primero B'];
    for (const name of students) await expect(page.getByText(name).first()).toBeVisible();
    const { data } = await teacher.graphql(
      'academico',
      '{ estudiantesDeMiSemestre { total elementos { nombre calificaciones { materia { semestre } } } } }',
    );
    const { total, elementos } = data.estudiantesDeMiSemestre;
    expect(total).toBe(2);
    expect(elementos.map((s: { nombre: string }) => s.nombre)).toEqual(students);
    for (const { calificaciones } of elementos) {
      expect(calificaciones.length).toBeGreaterThan(0);
      for (const grade of calificaciones) expect(grade.materia.semestre).toBe('PRIMERO');
    }

    // AND no ve a ningún estudiante asignado a `SEGUNDO`
    await expect(page.getByText(/Estudiante Segundo/)).toHaveCount(0);
  });

  test('[ACA-005] El docente registra y después edita una nota', async ({ playwright, browser, baseURL }) => {
    // GIVEN el docente semilla `docente.primero` y el estudiante `estudiante.primero.b` sin nota en la materia `S1-CALC1`
    const teacher = await signIn(playwright, browser, baseURL!, email('docente.primero'));
    const student = await signIn(playwright, browser, baseURL!, email('estudiante.primero.b'));
    const calculus = async () => {
      const { data } = await student.graphql('academico', GRADES);
      return data.misCalificaciones.filter((g: any) => g.materia.codigo === 'S1-CALC1');
    };
    expect(await calculus()).toEqual([]);
    const semester = await teacher.graphql('academico', '{ miSemestre { materias { id codigo } } }');
    const materiaId = semester.data.miSemestre.materias.find((m: any) => m.codigo === 'S1-CALC1').id;
    const register = async (nota: number) => {
      const result = await teacher.graphql(
        'academico',
        'mutation ($entrada: EntradaCalificacion!) { registrarCalificacion(entrada: $entrada) { nota } }',
        { entrada: { estudianteId: student.usuarioId, materiaId, nota } },
      );
      expect(result.errors).toBeUndefined();
    };

    // WHEN registra 7.5 en esa materia y después la cambia a 8.25
    await register(7.5);
    const [first] = await calculus();
    await register(8.25);

    // THEN el estudiante ve una sola nota en `S1-CALC1`, con valor 8.25
    const grades = await calculus();
    expect(grades).toHaveLength(1);
    expect(grades[0].nota).toBe(8.25);
    // AND `actualizadaEn` de esa nota es posterior a la del registro inicial
    expect(Date.parse(grades[0].actualizadaEn)).toBeGreaterThan(Date.parse(first.actualizadaEn));
  });
});
