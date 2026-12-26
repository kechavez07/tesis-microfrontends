import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { Rol } from '@tesis/shell-contract';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '../../src/App';
import { installHistoryBridge } from '../../src/historyBridge';
import type { ModuleLoader } from '../../src/loader';
import { createSessionStore, type SessionStore } from '../../src/session';

const stores: SessionStore[] = [];

function setup({
  path = '/',
  roles = ['ESTUDIANTE'] as Rol[],
  statuses = [200],
  postStatus = 204,
} = {}) {
  window.history.replaceState({}, '', path);
  installHistoryBridge(window);
  const fetch = vi.fn<typeof globalThis.fetch>(async (input) => {
    if (input !== '/bff/session') return new Response(null, { status: postStatus });
    const status = statuses.length > 1 ? statuses.shift() : statuses[0];
    return Response.json(
      {
        perfil: { usuarioId: '00000000-0000-4000-8000-000000000001', nombre: 'Ada Prueba' },
        roles,
        csrfToken: 'c'.repeat(32),
        estado: 'ACTIVA',
      },
      { status },
    );
  });
  const navigate = vi.fn();
  const store = createSessionStore({ fetch, navigate });
  stores.push(store);
  const load = vi.fn<ModuleLoader['load']>(async () => 'ready');
  const view = render(<App store={store} loader={{ load }} />);
  const element = (tag: string) => view.container.querySelector(tag);
  const mounted = (tag: string) =>
    waitFor(() => {
      const node = element(tag);
      expect(node).not.toBeNull();
      return node!;
    });
  return { load, navigate, fetch, element, mounted };
}

const go = (path: string) => act(async () => window.history.pushState({}, '', path));

afterEach(() => stores.splice(0).forEach((store) => store.dispose()));

describe('App del shell', () => {
  it.each(['ESTUDIANTE', 'DOCENTE'] as Rol[])('[FE-003] el menú de %s', async (rol) => {
    setup({ roles: [rol] });

    expect(await screen.findByRole('link', { name: 'Académico' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Biblioteca' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Administración' })).not.toBeInTheDocument();
    expect(screen.getByRole('main')).toBeInTheDocument();
  });

  it('[FE-003] el menú de ADMIN solo ofrece Administración, como enlace de documento', async () => {
    setup({ roles: ['ADMIN'] });

    expect(await screen.findByRole('link', { name: 'Administración' })).toHaveAttribute(
      'href',
      '/admin',
    );
    expect(screen.queryByRole('link', { name: 'Académico' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Biblioteca' })).not.toBeInTheDocument();
  });

  it.each(['/academico', '/biblioteca'])(
    '[FE-002] un ADMIN en %s ve "Sin acceso" y no se carga nada',
    async (path) => {
      const { load, element } = setup({ path, roles: ['ADMIN'] });

      expect(await screen.findByText('Sin acceso')).toBeInTheDocument();
      expect(load).not.toHaveBeenCalled();
      expect(element('mf-academico, mf-biblioteca')).toBeNull();
    },
  );

  it('[FE-013] una ruta profunda monta el módulo sin cambiar la URL', async () => {
    const { load, mounted } = setup({ path: '/biblioteca/una/ruta/profunda' });

    await mounted('mf-biblioteca');

    expect(load).toHaveBeenCalledWith('biblioteca');
    expect(window.location.pathname).toBe('/biblioteca/una/ruta/profunda');
  });

  it('[FE-017] cada montaje crea un elemento nuevo y retira el anterior', async () => {
    const { mounted, element } = setup({ path: '/academico' });
    const first = await mounted('mf-academico');

    await go('/biblioteca');
    await mounted('mf-biblioteca');
    expect(element('mf-academico')).toBeNull();
    await go('/academico');
    const second = await mounted('mf-academico');

    expect(second).not.toBe(first);
    expect(first.isConnected).toBe(false);
    expect(element('mf-biblioteca')).toBeNull();
  });

  it('[FE-017] una subruta del mismo módulo no lo vuelve a montar', async () => {
    const { mounted, element } = setup({ path: '/academico' });
    const first = await mounted('mf-academico');

    await go('/academico/cursos');

    expect(element('mf-academico')).toBe(first);
  });

  it('[FE-014] el menú añade exactamente una entrada al historial', async () => {
    const { mounted } = setup();
    const link = await screen.findByRole('link', { name: 'Biblioteca' });
    const before = window.history.length;

    await act(async () => link.click());

    await mounted('mf-biblioteca');
    expect(window.history.length).toBe(before + 1);
    expect(window.location.pathname).toBe('/biblioteca');
  });

  it('[FE-010] muestra "Módulo no disponible" y no crea el elemento', async () => {
    const { load, element } = setup({ path: '/', roles: ['ESTUDIANTE'] });
    load.mockResolvedValue('unavailable');

    await screen.findByRole('link', { name: 'Académico' });
    await go('/academico');

    expect(await screen.findByText('Módulo no disponible')).toBeInTheDocument();
    expect(element('mf-academico')).toBeNull();
  });

  it('[FE-021] si la sesión falla muestra "Reintentar" sin cargar módulos y permite reintentar', async () => {
    const { load, navigate, mounted, element } = setup({
      path: '/academico',
      statuses: [500, 200],
    });

    const retry = await screen.findByRole('button', { name: 'Reintentar' });
    expect(load).not.toHaveBeenCalled();
    expect(element('mf-academico')).toBeNull();
    expect(navigate).not.toHaveBeenCalled();
    await act(async () => retry.click());

    await mounted('mf-academico');
  });

  it('[FE-017] una carga que llega tarde no monta el módulo que ya se abandonó', async () => {
    const { load, element } = setup();
    let finish = () => {};
    load.mockImplementationOnce(() => new Promise((resolve) => (finish = () => resolve('ready'))));
    await screen.findByRole('link', { name: 'Académico' });

    await go('/academico');
    await go('/');
    await act(async () => finish());

    expect(element('mf-academico')).toBeNull();
  });

  it('[FE-016] al terminar la sesión retira el módulo', async () => {
    const { mounted, element } = setup({ path: '/academico' });
    await mounted('mf-academico');

    await act(async () => screen.getByRole('button', { name: 'Cerrar sesión' }).click());

    await waitFor(() => expect(element('mf-academico')).toBeNull());
  });

  it('[SES-009] un logout rechazado muestra un mensaje genérico', async () => {
    const { fetch } = setup();
    const button = await screen.findByRole('button', { name: 'Cerrar sesión' });
    fetch.mockResolvedValueOnce(new Response(null, { status: 403 }));

    await act(async () => button.click());

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo cerrar la sesión');
  });

  it('[SES-009] "Cerrar sesión" llama al logout y va a /sso', async () => {
    const { fetch, navigate } = setup();

    const button = await screen.findByRole('button', { name: 'Cerrar sesión' });
    await act(async () => button.click());

    expect(fetch.mock.calls.map(([url]) => url)).toContain('/bff/auth/logout');
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/sso'));
  });
});

const REVOCATION = '/bff/auth/consentimiento/revocacion';
const click = async (role: 'button' | 'link', name: string) =>
  fireEvent.click(await screen.findByRole(role, { name }));

describe('Mi cuenta', () => {
  it.each(['ESTUDIANTE', 'DOCENTE', 'ADMIN'] as Rol[])(
    '[BIO-018] %s llega a «Mi cuenta» desde la cabecera',
    async (rol) => {
      setup({ roles: [rol] });

      await click('link', 'Mi cuenta');

      expect(await screen.findByRole('heading', { name: 'Mi cuenta' })).toBeInTheDocument();
      expect(window.location.pathname).toBe('/mi-cuenta');
    },
  );

  it('[BIO-018] pide confirmación y no revoca hasta confirmar', async () => {
    const { fetch } = setup({ path: '/mi-cuenta' });

    await click('button', 'Revocar consentimiento');

    expect(screen.getByRole('group', { name: '¿Revocar el consentimiento?' })).toHaveFocus();
    expect(fetch).not.toHaveBeenCalledWith(REVOCATION, expect.anything());
  });

  it('[BIO-018] cancelar cierra la confirmación sin llamar al bff', async () => {
    const { fetch } = setup({ path: '/mi-cuenta' });

    await click('button', 'Revocar consentimiento');
    await click('button', 'Cancelar');

    expect(screen.queryByRole('group')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Revocar consentimiento' })).toHaveFocus();
    expect(fetch).not.toHaveBeenCalledWith(REVOCATION, expect.anything());
  });

  it('[BIO-018] tras revocar avisa que el siguiente ingreso pide un nuevo registro', async () => {
    const { navigate } = setup({ path: '/mi-cuenta' });

    await click('button', 'Revocar consentimiento');
    await click('button', 'Confirmar revocación');

    expect(await screen.findByRole('link', { name: 'Ir a iniciar sesión' })).toHaveAttribute(
      'href',
      '/sso',
    );
    expect(screen.getByRole('status')).toHaveTextContent(
      'En su siguiente ingreso se le pedirá un nuevo registro facial.',
    );
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[BIO-018] una revocación en curso no se puede enviar dos veces', async () => {
    const { fetch } = setup({ path: '/mi-cuenta' });

    await click('button', 'Revocar consentimiento');
    const confirm = screen.getByRole('button', { name: 'Confirmar revocación' });
    fireEvent.click(confirm);
    fireEvent.click(confirm);

    await screen.findByRole('link', { name: 'Ir a iniciar sesión' });
    expect(fetch.mock.calls.filter(([url]) => url === REVOCATION)).toHaveLength(1);
  });

  it('[BIO-018] si el bff no puede revocar, muestra un error genérico y permite repetir', async () => {
    setup({ path: '/mi-cuenta', postStatus: 503 });

    await click('button', 'Revocar consentimiento');
    await click('button', 'Confirmar revocación');

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No se pudo revocar el consentimiento. Inténtelo de nuevo.',
    );
    expect(screen.getByRole('button', { name: 'Confirmar revocación' })).toBeEnabled();
  });
});
