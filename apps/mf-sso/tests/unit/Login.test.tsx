import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '../../src/App';

// Fictitious data only (R12).
const EMAIL = 'ana@example.test';
const PASSWORD = 'clave-ficticia-123';

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });

const noContent = () => new Response(null, { status: 204 });

const session = (estado: 'ACTIVA' | 'PENDIENTE_ENROLAMIENTO') =>
  json(200, {
    perfil: { usuarioId: '00000000-0000-4000-8000-000000000001', nombre: 'Ana' },
    roles: ['ESTUDIANTE'],
    csrfToken: 'x'.repeat(32),
    estado,
    expiraInactividadEn: '2030-01-01T00:15:00Z',
    expiraAbsolutaEn: '2030-01-01T08:00:00Z',
  });

function setup(...responses: Response[]) {
  const fetchMock = vi.fn<typeof fetch>();
  for (const response of responses) fetchMock.mockResolvedValueOnce(response);
  // The start-up probe and the conditions are answered apart, so `responses` stays the script.
  vi.stubGlobal('fetch', (input: RequestInfo, init?: RequestInit) => {
    if (input === '/bff/session' && fetchMock.mock.calls.length === 0) {
      return Promise.resolve(json(401, { error: 'no_autenticado' }));
    }
    if (input === '/bff/auth/condiciones') {
      return Promise.resolve(json(200, { version: 'v1', texto: 'Condiciones ficticias' }));
    }
    return fetchMock(input, init);
  });
  const navigate = vi.fn<(url: string) => void>();
  render(<App navigate={navigate} />);
  return { fetchMock, navigate };
}

function type(label: RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

function submitPassword(email = EMAIL, password = PASSWORD) {
  type(/correo/i, email);
  type(/contraseña/i, password);
  fireEvent.click(screen.getByRole('button', { name: /continuar/i }));
}

async function submitTotp(code: string) {
  await screen.findByLabelText(/código/i);
  type(/código/i, code);
  fireEvent.click(screen.getByRole('button', { name: /verificar/i }));
}

afterEach(() => vi.unstubAllGlobals());

describe('login en /sso', () => {
  it('[AUT-001] envía la contraseña como JSON al bff con la cookie del mismo origen', async () => {
    const { fetchMock } = setup(json(200, { siguiente_factor: 'TOTP' }));

    submitPassword();
    await screen.findByLabelText(/código/i);

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe('/bff/auth/password');
    expect(init).toMatchObject({ method: 'POST', credentials: 'include' });
    expect(new Headers(init?.headers).get('Content-Type')).toBe('application/json');
    expect(JSON.parse(String(init?.body))).toEqual({ email: EMAIL, password: PASSWORD });
  });

  it('[AUT-003] pide el código TOTP cuando el siguiente factor es TOTP', async () => {
    setup(json(200, { siguiente_factor: 'TOTP' }));

    submitPassword();

    expect(await screen.findByLabelText(/código/i)).toBeInTheDocument();
    expect(screen.queryByLabelText(/contraseña/i)).not.toBeInTheDocument();
  });

  it('[AUT-001] con factor FACE anuncia el rostro y permite usar TOTP', async () => {
    setup(json(200, { siguiente_factor: 'FACE' }));

    submitPassword();
    expect(await screen.findByRole('heading', { name: /rostro/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /usar código/i }));

    expect(screen.getByLabelText(/código/i)).toBeInTheDocument();
  });

  it('[AUT-004] muestra el mismo mensaje genérico ante un 401', async () => {
    setup(json(401, { error: 'credenciales_invalidas' }));

    submitPassword();

    expect(await screen.findByRole('alert')).toHaveTextContent('Correo o contraseña incorrectos.');
    expect(screen.getByLabelText(/contraseña/i)).toBeInTheDocument();
  });

  it('[AUT-007] con TOTP válido y sesión ACTIVA navega a /', async () => {
    const { fetchMock, navigate } = setup(
      json(200, { siguiente_factor: 'TOTP' }),
      noContent(),
      session('ACTIVA'),
    );

    submitPassword();
    await submitTotp('123456');

    await waitFor(() => expect(navigate).toHaveBeenCalledWith('/'));
    expect(fetchMock.mock.calls[1][0]).toBe('/bff/auth/totp');
    expect(JSON.parse(String(fetchMock.mock.calls[1][1]?.body))).toEqual({ codigo: '123456' });
    expect(fetchMock.mock.calls[2][0]).toBe('/bff/session');
  });

  it('[AUT-007] con la sesión pendiente de enrolamiento no navega al shell', async () => {
    const { navigate } = setup(
      json(200, { siguiente_factor: 'TOTP' }),
      noContent(),
      session('PENDIENTE_ENROLAMIENTO'),
    );

    submitPassword();
    await submitTotp('123456');

    expect(await screen.findByRole('heading', { name: /registro/i })).toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[AUT-007] un código rechazado muestra un mensaje genérico y no navega', async () => {
    const { navigate } = setup(
      json(200, { siguiente_factor: 'TOTP' }),
      json(401, { error: 'verificacion_no_superada' }),
    );

    submitPassword();
    await submitTotp('000000');

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo verificar el código.');
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[AUT-007] un 502 en TOTP muestra un mensaje genérico sin detalles (R14)', async () => {
    const { navigate } = setup(
      json(200, { siguiente_factor: 'TOTP' }),
      json(502, { error: 'error_interno' }),
    );

    submitPassword();
    await submitTotp('123456');

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No se pudo completar el inicio de sesión. Inténtelo de nuevo.',
    );
    expect(screen.queryByText(/502|error_interno|enrolamiento/i)).not.toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[AUT-007] no navega si no puede leer la sesión tras el TOTP', async () => {
    const { navigate } = setup(
      json(200, { siguiente_factor: 'TOTP' }),
      noContent(),
      json(401, { error: 'no_autenticado' }),
    );

    submitPassword();
    await submitTotp('123456');

    expect(await screen.findByRole('alert')).toHaveTextContent(/no se pudo completar/i);
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[AUT-004] un fallo de red muestra el mensaje genérico', async () => {
    const { fetchMock } = setup();
    fetchMock.mockRejectedValueOnce(new TypeError('network down'));

    submitPassword();

    expect(await screen.findByRole('alert')).toHaveTextContent(/no se pudo completar/i);
    expect(screen.getByRole('button', { name: /continuar/i })).toBeEnabled();
  });

  it('no ofrece TOTP cuando la cuenta requiere el primer ingreso', async () => {
    setup(json(200, { siguiente_factor: 'CAMBIO_PASSWORD' }));

    submitPassword();

    expect(await screen.findByRole('heading', { name: /primer ingreso/i })).toBeInTheDocument();
    expect(screen.queryByLabelText(/código/i)).not.toBeInTheDocument();
  });

  it('no permite volver al inicio con una verificación en curso', async () => {
    const { fetchMock } = setup(json(200, { siguiente_factor: 'TOTP' }));
    fetchMock.mockReturnValueOnce(new Promise<Response>(() => {}));

    submitPassword();
    await submitTotp('123456');

    expect(screen.getByRole('button', { name: /verificar/i })).toBeDisabled();
    expect(screen.getByRole('button', { name: /volver al inicio/i })).toBeDisabled();
  });

  it('[SES-002] no escribe nada en el almacenamiento del navegador', async () => {
    const write = vi.spyOn(Storage.prototype, 'setItem');
    const { navigate } = setup(
      json(200, { siguiente_factor: 'TOTP' }),
      noContent(),
      session('ACTIVA'),
    );

    submitPassword();
    await submitTotp('123456');
    await waitFor(() => expect(navigate).toHaveBeenCalled());

    expect(write).not.toHaveBeenCalled();
    expect(document.cookie).toBe('');
    write.mockRestore();
  });
});
