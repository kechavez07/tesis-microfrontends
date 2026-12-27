import { fireEvent, waitFor, within } from '@testing-library/dom';
import userEvent from '@testing-library/user-event';
import { readFileSync, existsSync } from 'node:fs';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { registerAcademicElement } from '../../src/element';
import { fakeBff, grade, SCHEMA_PATH, SUBJECTS, type Student } from './fake-bff';
import { fakeShell, type FakeShell } from './fake-shell';

const student = { usuarioId: 'u-1', nombre: 'Ana Prueba', roles: ['ESTUDIANTE' as const] };
const otherStudent = { usuarioId: 'u-3', nombre: 'Eva Prueba', roles: ['ESTUDIANTE' as const] };
const teacher = { usuarioId: 'u-2', nombre: 'Luis Prueba', roles: ['DOCENTE' as const] };
const globals = window as unknown as { __shell?: FakeShell };
const CONTRACT = '../../contracts/graphql/academico.graphql';

const firstSemester = { semestre: 'PRIMERO', materias: SUBJECTS };
const classmates = (): Student[] => [
  { id: 'e1', nombre: 'Estudiante Primero A', calificaciones: [grade('e1', SUBJECTS[0]!, 8.5)] },
  { id: 'e2', nombre: 'Estudiante Primero B', calificaciones: [] },
];

function mount(shell: FakeShell, bff: ReturnType<typeof fakeBff>) {
  globals.__shell = shell;
  vi.stubGlobal('fetch', bff.fetch);
  const element = document.createElement('mf-academico');
  document.body.appendChild(element);
  // Testing Library queries do not cross shadow roots: scope them to the module's container.
  const root = () => element.shadowRoot!.querySelector('div')!;
  return { element, view: () => within(root()) };
}

describe('<mf-academico> courses and grades', () => {
  beforeAll(() => registerAcademicElement());

  beforeEach(() => history.replaceState(null, '', '/academico'));

  afterEach(() => {
    document.body.replaceChildren();
    delete globals.__shell;
    vi.unstubAllGlobals();
  });

  // The test image only carries apps/mf-academico and packages/, so this runs in a checkout.
  it.skipIf(!existsSync(CONTRACT))('keeps the SDL fixture equal to the contract', () => {
    expect(readFileSync(SCHEMA_PATH, 'utf8')).toBe(readFileSync(CONTRACT, 'utf8'));
  });

  it('[ACA-001] shows the semester of the student and its subjects', async () => {
    const bff = fakeBff({ semester: firstSemester });

    const { view } = mount(fakeShell(student), bff);

    expect(await view().findByRole('heading', { name: 'Primer semestre' })).toBeTruthy();
    const items = view().getAllByRole('listitem');
    expect(items.map((item) => item.textContent)).toEqual(
      SUBJECTS.map((m) => `${m.codigo} ${m.nombre}`),
    );
  });

  it('[ACA-001] calls only /graphql/academico with the cookie and the CSRF token', async () => {
    const bff = fakeBff({ semester: firstSemester });

    const { view } = mount(fakeShell(student), bff);
    await view().findByRole('heading', { name: 'Primer semestre' });

    expect(bff.calls.length).toBeGreaterThan(0);
    for (const call of bff.calls) {
      expect(call.url).toBe('/graphql/academico');
      expect(call.credentials).toBe('include');
      expect(call.headers.get('X-CSRF-Token')).toBe('test-csrf');
      expect(call.headers.get('Content-Type')).toBe('application/json');
    }
  });

  it('[ACA-004] says there is no semester and no grades without an assignment', async () => {
    const user = userEvent.setup();
    const { view } = mount(fakeShell(student), fakeBff());

    expect(await view().findByText('No tienes un semestre asignado.')).toBeTruthy();
    await user.click(view().getByRole('link', { name: 'Mis calificaciones' }));
    expect(await view().findByText('Todavía no tienes calificaciones.')).toBeTruthy();
  });

  it('[ACA-002] shows the grades of the student with their subject', async () => {
    const user = userEvent.setup();
    const bff = fakeBff({
      semester: firstSemester,
      grades: [grade('u-1', SUBJECTS[0]!, 8.5), grade('u-1', SUBJECTS[2]!, 7)],
    });
    const { view } = mount(fakeShell(student), bff);

    await user.click(await view().findByRole('link', { name: 'Mis calificaciones' }));

    const table = await view().findByRole('table', { name: 'Mis calificaciones' });
    const rows = within(table).getAllByRole('row').slice(1);
    expect(rows.map((row) => row.textContent)).toEqual([
      'Programación IPrimer semestre8.50',
      'Matemática DiscretaPrimer semestre7.00',
    ]);
    expect(location.pathname).toBe('/academico/calificaciones');
  });

  it('[ACA-003] shows the teacher every student of the semester with their grades', async () => {
    const bff = fakeBff({ semester: firstSemester, students: classmates() });

    const { view } = mount(fakeShell(teacher), bff);

    const first = await view().findByRole('table', { name: 'Estudiante Primero A' });
    expect(within(first).getByLabelText('Nota en Programación I')).toHaveProperty('value', '8.50');
    expect(within(first).getByLabelText('Nota en Cálculo I')).toHaveProperty('value', '');
    expect(view().getByRole('table', { name: 'Estudiante Primero B' })).toBeTruthy();
    expect(view().getAllByRole('table')).toHaveLength(2);
    expect(bff.calls.map((call) => call.operation)).not.toContain('MisCalificaciones');
  });

  it('[ACA-003] pages through a semester with more students than one page', async () => {
    const user = userEvent.setup();
    const students = Array.from({ length: 21 }, (_, i) => ({
      id: `e${i}`,
      nombre: `Estudiante ${i}`,
      calificaciones: [],
    }));
    const { view } = mount(fakeShell(teacher), fakeBff({ semester: firstSemester, students }));
    await view().findByRole('table', { name: 'Estudiante 0' });
    expect(view().queryByRole('table', { name: 'Estudiante 20' })).toBeNull();

    await user.click(view().getByRole('button', { name: 'Siguiente' }));

    expect(await view().findByRole('table', { name: 'Estudiante 20' })).toBeTruthy();
    expect(view().queryByRole('table', { name: 'Estudiante 0' })).toBeNull();
  });

  async function gradeCell() {
    const bff = fakeBff({ semester: firstSemester, students: classmates() });
    const { view } = mount(fakeShell(teacher), bff);
    const table = await view().findByRole('table', { name: 'Estudiante Primero B' });
    const cell = () => within(table);
    const input = () => cell().getByLabelText<HTMLInputElement>('Nota en Cálculo I');
    const save = () => cell().getByRole('button', { name: 'Guardar nota de Cálculo I' });
    return { bff, view, input, save };
  }

  it('[ACA-005] registers a grade and then edits it', async () => {
    const user = userEvent.setup();
    const { bff, view, input, save } = await gradeCell();

    await user.type(input(), '7.5');
    await user.click(save());
    await waitFor(() => expect(input().value).toBe('7.50'));

    // user.clear() cannot check focus inside a shadowRoot.
    fireEvent.change(input(), { target: { value: '8.25' } });
    await user.click(save());
    await waitFor(() => expect(input().value).toBe('8.25'));

    expect(bff.mutations().map((call) => call.variables)).toEqual([
      { entrada: { estudianteId: 'e2', materiaId: 'm2', nota: 7.5 } },
      { entrada: { estudianteId: 'e2', materiaId: 'm2', nota: 8.25 } },
    ]);
    expect(bff.data.students[1]!.calificaciones).toHaveLength(1);
    expect(view().getByRole('status').textContent).toBe('Nota guardada.');
  });

  it.each(['', '-0.01', '10.01', '7.125'])(
    '[ACA-012] does not send the grade "%s"',
    async (value) => {
      const { bff, view, input, save } = await gradeCell();

      fireEvent.change(input(), { target: { value } });
      fireEvent.submit(save().closest('form')!);

      expect((await view().findByRole('alert')).textContent).toBe(
        'La nota debe estar entre 0 y 10, con dos decimales como máximo.',
      );
      expect(input().getAttribute('aria-invalid')).toBe('true');
      expect(bff.mutations()).toHaveLength(0);
    },
  );

  it.each(['0', '10', '8,5'])('[ACA-012] sends the valid grade %s', async (value) => {
    const user = userEvent.setup();
    const { bff, input, save } = await gradeCell();

    await user.type(input(), value);
    await user.click(save());

    await waitFor(() => expect(bff.mutations()).toHaveLength(1));
  });

  it.each([
    ['FORBIDDEN', 'No tienes permiso para esta operación.'],
    ['BAD_USER_INPUT', 'La solicitud no es válida.'],
  ] as const)('[ACA-008] shows its own message for a %s rejection', async (code, message) => {
    const user = userEvent.setup();
    const { bff, view, input, save } = await gradeCell();
    bff.failWith('registrarCalificacion', code);

    await user.type(input(), '9');
    await user.click(save());

    expect((await view().findByRole('alert')).textContent).toBe(message);
    expect(input().value).toBe('9');
    expect(input().closest('main')!.textContent).not.toContain('Operación no permitida');
  });

  it('[ACA-007] shows a generic error and retries when the query is rejected', async () => {
    const user = userEvent.setup();
    const bff = fakeBff({ semester: firstSemester });
    bff.respondWith(403);
    const shell = fakeShell(student);
    const { view } = mount(shell, bff);

    expect((await view().findByRole('alert')).textContent).toContain(
      'No se pudieron cargar los datos.',
    );
    // A 403 is never the end of the session (contracts/shell-api.md).
    expect(shell.logout).not.toHaveBeenCalled();

    bff.respondWith(200);
    await user.click(view().getByRole('button', { name: 'Reintentar' }));
    expect(await view().findByRole('heading', { name: 'Primer semestre' })).toBeTruthy();
  });

  it('[FE-016] ends the session through the shell on a 401', async () => {
    const bff = fakeBff();
    bff.respondWith(401);
    const shell = fakeShell(student);

    mount(shell, bff);

    await waitFor(() => expect(shell.logout).toHaveBeenCalled());
  });

  it('[FE-016] clears the cache so the next session never sees previous data', async () => {
    const bff = fakeBff({ semester: firstSemester });
    const shell = fakeShell(student);
    const { view } = mount(shell, bff);
    await view().findByRole('heading', { name: 'Primer semestre' });

    shell.end();
    expect(view().queryByRole('heading', { name: 'Primer semestre' })).toBeNull();
    bff.holdResponses();
    shell.start(otherStudent);

    expect(view().getByText('Eva Prueba')).toBeTruthy();
    expect(view().queryByRole('heading', { name: 'Primer semestre' })).toBeNull();
  });

  it('[FE-015] requests no academic data for a role without views', async () => {
    const bff = fakeBff();

    const { view } = mount(
      fakeShell({ usuarioId: 'u-9', nombre: 'Admin Prueba', roles: ['ADMIN'] }),
      bff,
    );

    expect(await view().findByText('Admin Prueba')).toBeTruthy();
    expect(bff.calls).toHaveLength(0);
  });
});
