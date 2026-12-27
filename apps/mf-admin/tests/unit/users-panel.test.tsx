import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { UsersPanel } from '../../components/UsersPanel';
import { fakeBff, user } from './fake-bff';

const rowOf = (email: string) => screen.getByRole('cell', { name: email }).closest('tr')!;
const rowsReady = (email: string) => screen.findByRole('cell', { name: email });
const type = (label: string, value: string, form: HTMLElement) =>
  fireEvent.change(within(form).getByLabelText(label), { target: { value } });
const click = (name: string, scope = screen.getByRole('main')) =>
  fireEvent.click(within(scope).getByRole('button', { name }));

function renderPanel() {
  render(
    <main>
      <UsersPanel />
    </main>,
  );
}

async function submitNewUser(rol = 'ESTUDIANTE') {
  const form = screen.getByRole('form', { name: 'Crear usuario' });
  type('Correo', 'nueva@uni.test', form);
  type('Nombre completo', 'Nueva Persona', form);
  type('Rol', rol, form);
  if (rol !== 'ADMIN') type('Semestre', 'SEGUNDO', form);
  click('Crear', form);
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('user list', () => {
  it('[ADM-001] lists email, name, role, state and semester in the server order', async () => {
    const bff = fakeBff({
      users: [
        user('a', 'ana@uni.test', 'ADMIN'),
        user('b', 'beto@uni.test', 'ESTUDIANTE'),
        user('c', 'caro@uni.test', 'DOCENTE', 'BLOQUEADO'),
      ],
      semesters: { b: 'PRIMERO' },
    });

    renderPanel();
    await rowsReady('ana@uni.test');

    const emails = screen
      .getAllByRole('row')
      .slice(1)
      .map((row) => within(row).getAllByRole('cell')[0].textContent);
    expect(emails).toEqual(['ana@uni.test', 'beto@uni.test', 'caro@uni.test']);
    expect(rowOf('beto@uni.test')).toHaveTextContent('Nombre bESTUDIANTEACTIVOPrimer semestre');
    expect(rowOf('caro@uni.test')).toHaveTextContent('DOCENTEBLOQUEADOSin semestre');
    expect(bff.variablesOf('Asignaciones')).toEqual([{ usuarioIds: ['b', 'c'] }]);
  });

  it('[ADM-001] pages with limite and desplazamiento', async () => {
    const users = Array.from({ length: 21 }, (_, i) =>
      user(`u${i}`, `u${String(i).padStart(2, '0')}@uni.test`, 'ADMIN'),
    );
    const bff = fakeBff({ users });

    renderPanel();
    await rowsReady('u00@uni.test');
    expect(screen.getByRole('button', { name: 'Anterior' })).toBeDisabled();
    click('Siguiente');
    await rowsReady('u20@uni.test');

    expect(bff.variablesOf('Usuarios')).toEqual([
      { limite: 20, desplazamiento: 0 },
      { limite: 20, desplazamiento: 20 },
    ]);
    expect(screen.getByRole('button', { name: 'Siguiente' })).toBeDisabled();
    // Nobody to ask about: asignaciones rejects an empty list.
    expect(bff.variablesOf('Asignaciones')).toEqual([]);
  });

  it('keeps the list when the academic module fails', async () => {
    fakeBff({
      users: [user('b', 'beto@uni.test', 'ESTUDIANTE')],
      failures: { Asignaciones: ['INTERNAL_SERVER_ERROR'] },
    });

    renderPanel();
    await rowsReady('beto@uni.test');

    expect(rowOf('beto@uni.test')).toHaveTextContent('No disponible');
  });

  it('shows the generic catalogue message, never the server text', async () => {
    fakeBff({ failures: { Usuarios: ['FORBIDDEN'] } });

    renderPanel();

    expect(await screen.findByRole('alert')).toHaveTextContent('Operación no permitida');
    expect(screen.queryByText(/server detail/)).not.toBeInTheDocument();
  });
});

describe('user creation', () => {
  it('[ADM-003] creates, assigns the semester and shows the temporary password once', async () => {
    const bff = fakeBff({ users: [] });
    renderPanel();
    await screen.findByRole('form', { name: 'Crear usuario' });

    await submitNewUser();
    await rowsReady('nueva@uni.test');

    expect(bff.variablesOf('CrearUsuario')).toEqual([
      { entrada: { email: 'nueva@uni.test', nombreCompleto: 'Nueva Persona', rol: 'ESTUDIANTE' } },
    ]);
    expect(bff.variablesOf('AsignarSemestre')).toEqual([
      {
        entrada: {
          usuarioId: 'new-1',
          perfil: 'ESTUDIANTE',
          semestre: 'SEGUNDO',
          nombre: 'Nueva Persona',
        },
      },
    ]);
    expect(bff.urlsOf('CrearUsuario')).toEqual(['/graphql/admin']);
    expect(bff.urlsOf('AsignarSemestre')).toEqual(['/graphql/academico']);
    expect(rowOf('nueva@uni.test')).toHaveTextContent('ACTIVOSegundo semestre');
    expect(screen.getByText('Temp-Password-123')).toBeInTheDocument();

    click('Ocultar contraseña');

    expect(screen.queryByText('Temp-Password-123')).not.toBeInTheDocument();
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });

  it('[ADM-003] retries only the semester assignment when it fails', async () => {
    const bff = fakeBff({ users: [], failures: { AsignarSemestre: ['INTERNAL_SERVER_ERROR'] } });
    renderPanel();
    await screen.findByRole('form', { name: 'Crear usuario' });

    await submitNewUser('DOCENTE');
    const retry = await screen.findByRole('button', { name: 'Reintentar' });
    expect(screen.getByText('Temp-Password-123')).toBeInTheDocument();

    fireEvent.click(retry);
    await waitFor(() => expect(rowOf('nueva@uni.test')).toHaveTextContent('Segundo semestre'));

    expect(bff.variablesOf('CrearUsuario')).toHaveLength(1);
    expect(bff.variablesOf('AsignarSemestre')).toHaveLength(2);
    expect(screen.queryByRole('button', { name: 'Reintentar' })).not.toBeInTheDocument();
  });

  it('does not ask for a semester for an ADMIN', async () => {
    const bff = fakeBff({ users: [] });
    renderPanel();
    await screen.findByRole('form', { name: 'Crear usuario' });

    await submitNewUser('ADMIN');
    await rowsReady('nueva@uni.test');

    expect(bff.variablesOf('AsignarSemestre')).toEqual([]);
  });

  it('reports a repeated email and assigns nothing', async () => {
    const bff = fakeBff({ users: [], failures: { CrearUsuario: ['EMAIL_EN_USO'] } });
    renderPanel();
    await screen.findByRole('form', { name: 'Crear usuario' });

    await submitNewUser();

    expect(await screen.findByRole('alert')).toHaveTextContent('El correo ya está registrado');
    expect(bff.variablesOf('AsignarSemestre')).toEqual([]);
    expect(screen.queryByText('Temp-Password-123')).not.toBeInTheDocument();
  });
});

describe('role and semester change', () => {
  async function edit(email: string, rol: string, semestre?: string) {
    await rowsReady(email);
    click('Editar', rowOf(email));
    const form = screen.getByRole('form', { name: `Editar ${email}` });
    type('Rol', rol, form);
    if (semestre) type('Semestre', semestre, form);
    click('Guardar', form);
    await waitFor(() => expect(screen.queryByRole('form', { name: `Editar ${email}` })).toBeNull());
  }

  it('[ADM-005] changes the role and then reassigns the semester', async () => {
    const bff = fakeBff({
      users: [user('b', 'beto@uni.test', 'ESTUDIANTE')],
      semesters: { b: 'SEGUNDO' },
    });
    renderPanel();

    await edit('beto@uni.test', 'DOCENTE');

    expect(bff.variablesOf('CambiarRol')).toEqual([{ usuarioId: 'b', rol: 'DOCENTE' }]);
    expect(bff.variablesOf('AsignarSemestre')).toEqual([
      { entrada: { usuarioId: 'b', perfil: 'DOCENTE', semestre: 'SEGUNDO', nombre: 'Nombre b' } },
    ]);
    await waitFor(() => expect(rowOf('beto@uni.test')).toHaveTextContent('DOCENTE'));
  });

  it('[ADM-005] withdraws the assignment when the new role is ADMIN', async () => {
    const bff = fakeBff({
      users: [user('b', 'beto@uni.test', 'DOCENTE')],
      semesters: { b: 'PRIMERO' },
    });
    renderPanel();

    await edit('beto@uni.test', 'ADMIN');

    expect(bff.variablesOf('RetirarAsignacion')).toEqual([{ usuarioId: 'b' }]);
    expect(bff.variablesOf('AsignarSemestre')).toEqual([]);
  });

  it('changes only the semester without touching the role (no session revocation)', async () => {
    const bff = fakeBff({
      users: [user('b', 'beto@uni.test', 'ESTUDIANTE')],
      semesters: { b: 'PRIMERO' },
    });
    renderPanel();

    await edit('beto@uni.test', 'ESTUDIANTE', 'SEGUNDO');

    expect(bff.variablesOf('CambiarRol')).toEqual([]);
    expect(bff.variablesOf('AsignarSemestre')).toHaveLength(1);
  });
});

describe('deactivation', () => {
  it('[ADM-006] asks for confirmation and shows the user as SUSPENDIDO', async () => {
    const bff = fakeBff({ users: [user('c', 'caro@uni.test', 'ADMIN')] });
    renderPanel();
    await rowsReady('caro@uni.test');

    click('Desactivar', rowOf('caro@uni.test'));
    expect(bff.variablesOf('DesactivarUsuario')).toEqual([]);
    click('Confirmar desactivación', rowOf('caro@uni.test'));

    await waitFor(() => expect(rowOf('caro@uni.test')).toHaveTextContent('SUSPENDIDO'));
    expect(bff.variablesOf('DesactivarUsuario')).toEqual([{ usuarioId: 'c' }]);
  });

  it('[ADM-006] offers a retry even though the user already shows as SUSPENDIDO', async () => {
    // ADM-007: auth-svc suspends first; the revocation in the bff is what failed.
    const bff = fakeBff({
      users: [user('c', 'caro@uni.test', 'ADMIN')],
      failures: { DesactivarUsuario: ['INTERNAL_SERVER_ERROR'] },
    });
    renderPanel();
    await rowsReady('caro@uni.test');

    click('Desactivar', rowOf('caro@uni.test'));
    click('Confirmar desactivación', rowOf('caro@uni.test'));
    const retry = await screen.findByRole('button', { name: 'Reintentar' });
    await waitFor(() => expect(rowOf('caro@uni.test')).toHaveTextContent('SUSPENDIDO'));
    fireEvent.click(retry);

    await waitFor(() => expect(screen.queryByRole('button', { name: 'Reintentar' })).toBeNull());
    expect(bff.variablesOf('DesactivarUsuario')).toHaveLength(2);
  });

  it('[ADM-006] can repeat the deactivation of a SUSPENDIDO user after a reload', async () => {
    const bff = fakeBff({ users: [user('c', 'caro@uni.test', 'ADMIN', 'SUSPENDIDO')] });
    renderPanel();
    await rowsReady('caro@uni.test');

    click('Repetir desactivación', rowOf('caro@uni.test'));
    click('Confirmar desactivación', rowOf('caro@uni.test'));

    await waitFor(() => expect(bff.variablesOf('DesactivarUsuario')).toEqual([{ usuarioId: 'c' }]));
  });

  it('[ADM-006] drops the data when another tab ends the session', async () => {
    const assign = vi.fn();
    fakeBff({ users: [user('c', 'caro@uni.test', 'ADMIN')] });
    vi.stubGlobal('location', { assign });
    renderPanel();
    await rowsReady('caro@uni.test');

    const other = new BroadcastChannel('auth');
    other.postMessage({ type: 'session:ended', reason: 'logout' });

    await waitFor(() => expect(assign).toHaveBeenCalledWith('/sso'));
    expect(screen.queryByRole('cell', { name: 'caro@uni.test' })).not.toBeInTheDocument();
    other.close();
  });
});
