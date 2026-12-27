import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '../../src/App';

// Fictitious data only.
const CSRF = 'c'.repeat(32);

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });

const noContent = () => new Response(null, { status: 204 });

const pendingSession = () =>
  json(200, {
    perfil: { usuarioId: '00000000-0000-4000-8000-000000000001', nombre: 'Ana' },
    roles: ['ESTUDIANTE'],
    csrfToken: CSRF,
    estado: 'PENDIENTE_ENROLAMIENTO',
    expiraInactividadEn: '2030-01-01T00:15:00Z',
    expiraAbsolutaEn: '2030-01-01T00:15:00Z',
  });

const channels: BroadcastChannel[] = [];

/** Plays the part of another tab: records what mf-sso publishes on `auth`. */
function otherTab() {
  const channel = new BroadcastChannel('auth');
  const received: unknown[] = [];
  channel.onmessage = (event) => received.push(event.data);
  channels.push(channel);
  return { channel, received };
}

async function signIn(...afterTotp: Response[]) {
  const fetchMock = vi.fn<typeof fetch>();
  for (const response of [json(200, { siguiente_factor: 'TOTP' }), noContent(), ...afterTotp]) {
    fetchMock.mockResolvedValueOnce(response);
  }
  // The start-up probe and the conditions are answered apart, so the script above is unchanged.
  vi.stubGlobal('fetch', (input: RequestInfo, init?: RequestInit) => {
    if (input === '/bff/session' && fetchMock.mock.calls.length === 0) {
      return Promise.resolve(json(401, { error: 'no_autenticado' }));
    }
    if (input === '/bff/auth/condiciones') {
      return Promise.resolve(json(200, { version: 'v1', texto: 'Condiciones ficticias' }));
    }
    return fetchMock(input, init);
  });
  render(<App navigate={vi.fn()} />);

  fireEvent.change(screen.getByLabelText(/correo/i), { target: { value: 'ana@example.test' } });
  fireEvent.change(screen.getByLabelText(/contraseña/i), { target: { value: 'clave-ficticia' } });
  fireEvent.click(screen.getByRole('button', { name: /continuar/i }));
  fireEvent.change(await screen.findByLabelText(/código/i), { target: { value: '123456' } });
  fireEvent.click(screen.getByRole('button', { name: /verificar/i }));
  return fetchMock;
}

const signOut = async () =>
  fireEvent.click(await screen.findByRole('button', { name: /cerrar sesión/i }));

const onPasswordStep = () => screen.findByRole('heading', { name: 'Iniciar sesión' });

afterEach(() => {
  vi.unstubAllGlobals();
  for (const channel of channels.splice(0)) channel.close();
});

describe('sesión en /sso', () => {
  it('[SES-011] cierra la sesión con el token CSRF y avisa a las demás pestañas', async () => {
    const tab = otherTab();
    const fetchMock = await signIn(pendingSession(), noContent());

    await signOut();

    await onPasswordStep();
    const [url, init] = fetchMock.mock.calls[3];
    expect(url).toBe('/bff/auth/logout');
    expect(init).toMatchObject({ method: 'POST', credentials: 'include' });
    expect(new Headers(init?.headers).get('X-CSRF-Token')).toBe(CSRF);
    // The bff rejects any state-changing request without it, even with no body.
    expect(new Headers(init?.headers).get('Content-Type')).toBe('application/json');
    await waitFor(() =>
      expect(tab.received).toEqual([{ type: 'session:ended', reason: 'logout' }]),
    );
  });

  it('[SES-010] un 401 al cerrar sesión publica session:ended y vuelve al inicio', async () => {
    const tab = otherTab();
    await signIn(pendingSession(), json(401, { error: 'no_autenticado' }));

    await signOut();

    await onPasswordStep();
    await waitFor(() =>
      expect(tab.received).toEqual([{ type: 'session:ended', reason: 'expired' }]),
    );
  });

  it('[SES-014] un 403 no termina la sesión', async () => {
    const tab = otherTab();
    await signIn(pendingSession(), json(403, { error: 'prohibido' }));

    await signOut();

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo cerrar la sesión.');
    expect(screen.getByRole('button', { name: /cerrar sesión/i })).toBeEnabled();
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(tab.received).toEqual([]);
  });

  it('[SES-010] un TOTP rechazado no es un fin de sesión', async () => {
    const tab = otherTab();
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(json(401, { error: 'credenciales_invalidas' }));
    vi.stubGlobal('fetch', fetchMock);
    render(<App navigate={vi.fn()} />);

    fireEvent.change(screen.getByLabelText(/correo/i), { target: { value: 'ana@example.test' } });
    fireEvent.change(screen.getByLabelText(/contraseña/i), { target: { value: 'mala' } });
    fireEvent.click(screen.getByRole('button', { name: /continuar/i }));

    await screen.findByRole('alert');
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(tab.received).toEqual([]);
  });

  it('[SES-009] un session:ended de otra pestaña vuelve al inicio', async () => {
    const tab = otherTab();
    await signIn(pendingSession());
    await screen.findByRole('button', { name: /cerrar sesión/i });

    tab.channel.postMessage({ type: 'session:ended', reason: 'logout' });

    await onPasswordStep();
  });
});
