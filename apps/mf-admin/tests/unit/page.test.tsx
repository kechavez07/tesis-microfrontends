import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

const cookieValue = vi.hoisted(() => ({ sid: undefined as string | undefined }));

vi.mock('next/headers', () => ({
  cookies: async () => ({
    get: (name: string) =>
      name === '__Host-sid' && cookieValue.sid ? { name, value: cookieValue.sid } : undefined,
  }),
}));
vi.mock('../../components/UsersPanel', () => ({ UsersPanel: () => <p>users panel</p> }));
vi.mock('../../components/GoToSso', () => ({ GoToSso: () => <p>to sso</p> }));

import Page from '../../app/page';

function stubBff(status: number, body: unknown = {}) {
  const fetchMock = vi.fn(async () => Response.json(body, { status }));
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

const session = (roles: string[], estado = 'ACTIVA') => ({ estado, roles });

async function renderPage() {
  render(await Page());
}

afterEach(() => {
  cookieValue.sid = undefined;
  vi.unstubAllGlobals();
});

describe('server-side access to /admin', () => {
  it('[ADM-001] renders the panel for an ADMIN, forwarding only the session cookie', async () => {
    cookieValue.sid = 'opaque-sid';
    const fetchMock = stubBff(200, session(['ADMIN']));

    await renderPage();

    expect(screen.getByRole('heading', { level: 1, name: 'Administración' })).toBeInTheDocument();
    expect(screen.getByText('users panel')).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith('http://bff:3000/bff/session', {
      headers: { Cookie: '__Host-sid=opaque-sid' },
      cache: 'no-store',
    });
  });

  it.each(['ESTUDIANTE', 'DOCENTE'])('shows "Sin acceso" to %s with no admin data', async (rol) => {
    cookieValue.sid = 'opaque-sid';
    stubBff(200, session([rol]));

    await renderPage();

    expect(screen.getByRole('heading', { name: 'Sin acceso' })).toBeInTheDocument();
    expect(screen.queryByText('users panel')).not.toBeInTheDocument();
  });

  it('goes to /sso without calling the bff when there is no cookie', async () => {
    const fetchMock = stubBff(200, session(['ADMIN']));

    await renderPage();

    expect(screen.getByText('to sso')).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    ['an ended session', 401, {}],
    ['a pending enrolment', 200, session(['ADMIN'], 'PENDIENTE_ENROLAMIENTO')],
  ])('goes to /sso on %s', async (_case, status, body) => {
    cookieValue.sid = 'opaque-sid';
    stubBff(status, body);

    await renderPage();

    expect(screen.getByText('to sso')).toBeInTheDocument();
    expect(screen.queryByText('users panel')).not.toBeInTheDocument();
  });

  it('fails closed with a generic message when the bff does not answer', async () => {
    cookieValue.sid = 'opaque-sid';
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Promise.reject(new Error('ECONNREFUSED internal'))),
    );

    await renderPage();

    expect(screen.getByRole('alert')).toHaveTextContent('El servicio no está disponible');
    expect(screen.queryByText(/ECONNREFUSED/)).not.toBeInTheDocument();
    expect(screen.queryByText('users panel')).not.toBeInTheDocument();
  });
});
