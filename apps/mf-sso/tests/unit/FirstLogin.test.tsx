import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { StrictMode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '../../src/App';

// Fictitious data only (R12).
const EMAIL = 'ana@example.test';
const TEMPORARY = 'clave-temporal-ficticia';
const NEW_PASSWORD = 'clave-nueva-ficticia';
const SECRET = 'JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP';
const CSRF = 'c'.repeat(32);

const json = (status: number, body: unknown) => () =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
const noContent = () => new Response(null, { status: 204 });
const error = (status: number, code: string) => json(status, { error: code });

const nextFactor = (factor: string) => json(200, { siguiente_factor: factor });
const provisioning = json(200, {
  otpauth_uri: `otpauth://totp/Plataforma:${EMAIL}?secret=${SECRET}&issuer=Plataforma`,
});
const pendingSession = json(200, {
  perfil: { usuarioId: '00000000-0000-4000-8000-000000000001', nombre: 'Ana' },
  roles: ['ESTUDIANTE'],
  csrfToken: CSRF,
  estado: 'PENDIENTE_ENROLAMIENTO',
  expiraInactividadEn: '2030-01-01T00:15:00Z',
  expiraAbsolutaEn: '2030-01-01T00:15:00Z',
});
const conditions = (version = 'v1') =>
  json(200, { version, texto: `Condiciones ficticias ${version}` });

/** There is no session until the first TOTP code is confirmed. */
function sessionAfterConfirmation() {
  let confirmed = false;
  return {
    'GET /bff/session': [() => (confirmed ? pendingSession() : error(401, 'no_autenticado')())],
    'POST /bff/auth/totp/configuracion/confirmacion': [
      () => {
        confirmed = true;
        return noContent();
      },
    ],
  };
}

type Routes = Record<string, (() => Response)[]>;

/** Fake BFF by "METHOD url"; the last answer of a route repeats. No session by default. */
function setup(routes: Routes = {}) {
  const all: Routes = { 'GET /bff/session': [error(401, 'no_autenticado')], ...routes };
  const calls: { route: string; init: RequestInit }[] = [];
  vi.stubGlobal('fetch', async (input: RequestInfo, init: RequestInit = {}) => {
    const route = `${init.method ?? 'GET'} ${String(input)}`;
    calls.push({ route, init });
    const answers = all[route];
    if (!answers) throw new TypeError(`unexpected request: ${route}`);
    return (answers.length > 1 ? answers.shift()! : answers[0]!)();
  });
  const navigate = vi.fn<(url: string) => void>();
  render(
    <StrictMode>
      <App navigate={navigate} />
    </StrictMode>,
  );
  const sent = (route: string) => calls.filter((call) => call.route === route);
  const body = (route: string) => JSON.parse(String(sent(route)[0]?.init.body));
  return { calls, sent, body, navigate };
}

const type = (label: string | RegExp, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const press = (name: RegExp) => fireEvent.click(screen.getByRole('button', { name }));

function signIn() {
  type(/correo/i, EMAIL);
  type('Contraseña', TEMPORARY);
  press(/continuar/i);
}

async function changePassword(next = NEW_PASSWORD, repeated = next) {
  await screen.findByLabelText('Contraseña actual');
  type('Contraseña actual', TEMPORARY);
  type('Contraseña nueva', next);
  type('Repita la contraseña nueva', repeated);
  press(/cambiar contraseña/i);
}

async function confirmCode(code = '123456') {
  await screen.findByRole('img', { name: /código qr/i });
  type(/código de 6 dígitos/i, code);
  press(/activar/i);
}

const CHANGE = 'POST /bff/auth/password/cambio';
const SETUP = 'POST /bff/auth/totp/configuracion';
const CONFIRM = 'POST /bff/auth/totp/configuracion/confirmacion';
const CONDITIONS = 'GET /bff/auth/condiciones';
const ACCEPT = 'POST /bff/auth/condiciones/aceptacion';

const temporaryLogin = { 'POST /bff/auth/password': [nextFactor('CAMBIO_PASSWORD')] };
const unconfiguredLogin = { 'POST /bff/auth/password': [nextFactor('CONFIGURAR_TOTP')] };

const channels: BroadcastChannel[] = [];
function otherTab() {
  const channel = new BroadcastChannel('auth');
  const received: unknown[] = [];
  channel.onmessage = (event) => received.push(event.data);
  channels.push(channel);
  return { channel, received };
}

afterEach(() => {
  vi.unstubAllGlobals();
  for (const channel of channels.splice(0)) channel.close();
});

describe('primer ingreso: cambio de la contraseña temporal', () => {
  it('[AUT-015] una contraseña temporal lleva a cambiarla, sin pedir código', async () => {
    const { navigate } = setup(temporaryLogin);

    signIn();

    expect(await screen.findByLabelText('Contraseña nueva')).toBeInTheDocument();
    expect(screen.queryByLabelText(/código/i)).not.toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[AUT-016] envía ambas contraseñas al bff y pasa a configurar TOTP', async () => {
    const { sent, body } = setup({
      ...temporaryLogin,
      [CHANGE]: [nextFactor('CONFIGURAR_TOTP')],
      [SETUP]: [provisioning],
    });

    signIn();
    await changePassword();

    expect(await screen.findByRole('img', { name: /código qr/i })).toBeInTheDocument();
    expect(body(CHANGE)).toEqual({ password_actual: TEMPORARY, password_nueva: NEW_PASSWORD });
    expect(sent(CHANGE)[0]?.init.credentials).toBe('include');
    expect(sent(SETUP)).toHaveLength(1);
  });

  it('[AUT-016] con TOTP ya activado pide el código sin generar otro secreto', async () => {
    const { sent } = setup({ ...temporaryLogin, [CHANGE]: [nextFactor('TOTP')] });

    signIn();
    await changePassword();

    expect(await screen.findByRole('button', { name: /verificar/i })).toBeInTheDocument();
    expect(sent(SETUP)).toHaveLength(0);
  });

  it('[AUT-017] si la repetición no coincide no envía nada', async () => {
    const { sent } = setup(temporaryLogin);

    signIn();
    await changePassword(NEW_PASSWORD, 'otra-clave-ficticia');

    expect(await screen.findByRole('alert')).toHaveTextContent(/no coinciden/i);
    expect(sent(CHANGE)).toHaveLength(0);
  });

  it('[AUT-017] ante un 400 explica la política y permite reintentar', async () => {
    setup({ ...temporaryLogin, [CHANGE]: [error(400, 'solicitud_invalida')] });

    signIn();
    await changePassword('corta');

    expect(await screen.findByRole('alert')).toHaveTextContent(/12 y 256 caracteres/);
    expect(screen.getByRole('button', { name: /cambiar contraseña/i })).toBeEnabled();
  });

  it('[AUT-018] ante un 401 muestra un mensaje genérico y permite volver al inicio', async () => {
    setup({ ...temporaryLogin, [CHANGE]: [error(401, 'credenciales_invalidas')] });

    signIn();
    await changePassword();

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo cambiar la contraseña.');
    press(/volver al inicio/i);
    expect(screen.getByLabelText(/correo/i)).toBeInTheDocument();
  });
});

describe('primer ingreso: alta de TOTP', () => {
  it('[AUT-020] dibuja el QR en el navegador y pide el secreto una sola vez', async () => {
    const { calls, sent } = setup({ ...unconfiguredLogin, [SETUP]: [provisioning] });

    signIn();

    expect(await screen.findByRole('img', { name: /código qr/i })).toBeInTheDocument();
    expect(screen.getByText(SECRET)).toBeInTheDocument();
    expect(sent(SETUP)).toHaveLength(1);
    expect(new Headers(sent(SETUP)[0]?.init.headers).get('Content-Type')).toBe('application/json');
    // Every request stays on the BFF: no external QR service (R15).
    expect(calls.every(({ route }) => route.split(' ')[1]?.startsWith('/bff/'))).toBe(true);
  });

  it('[AUT-020] si no se puede generar el secreto muestra un mensaje genérico', async () => {
    setup({ ...unconfiguredLogin, [SETUP]: [error(403, 'prohibido')] });

    signIn();

    expect(await screen.findByRole('alert')).toHaveTextContent(/no se pudo completar/i);
    expect(screen.queryByRole('img', { name: /código qr/i })).not.toBeInTheDocument();
  });

  it('[AUT-021] al confirmar el código muestra las condiciones y olvida el secreto', async () => {
    const { body, navigate } = setup({
      ...unconfiguredLogin,
      [SETUP]: [provisioning],
      ...sessionAfterConfirmation(),
      [CONDITIONS]: [conditions()],
    });

    signIn();
    await confirmCode();

    expect(await screen.findByText('Condiciones ficticias v1')).toBeInTheDocument();
    expect(body(CONFIRM)).toEqual({ codigo: '123456' });
    expect(document.body.innerHTML).not.toContain(SECRET);
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[AUT-022] un código incorrecto deja el QR y no crea sesión', async () => {
    const { sent } = setup({
      ...unconfiguredLogin,
      [SETUP]: [provisioning],
      [CONFIRM]: [error(401, 'verificacion_no_superada')],
    });

    signIn();
    await confirmCode('000000');

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo verificar el código.');
    expect(screen.getByRole('img', { name: /código qr/i })).toBeInTheDocument();
    expect(sent(SETUP)).toHaveLength(1);
    expect(screen.queryByText(/condiciones ficticias/i)).not.toBeInTheDocument();
  });
});

describe('sesión pendiente de enrolamiento: condiciones', () => {
  const pending = { 'GET /bff/session': [pendingSession], [CONDITIONS]: [conditions()] };

  it('[FE-008] al abrir /sso con la sesión pendiente muestra las condiciones', async () => {
    setup(pending);

    expect(await screen.findByText('Condiciones ficticias v1')).toBeInTheDocument();
    expect(screen.queryByLabelText(/correo/i)).not.toBeInTheDocument();
  });

  it('sin sesión al abrir /sso muestra el login y no publica session:ended', async () => {
    const tab = otherTab();
    const { sent } = setup();

    await waitFor(() => expect(sent('GET /bff/session').length).toBeGreaterThan(0));
    tab.channel.postMessage('nothing');

    expect(screen.getByLabelText(/correo/i)).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(tab.received).toEqual([]);
  });

  it('[BIO-013] ofrece solo «Aceptar» y «Cerrar sesión», sin TOTP ni cámara', async () => {
    const getUserMedia = vi.fn();
    vi.stubGlobal('navigator', { mediaDevices: { getUserMedia } });
    setup(pending);

    await screen.findByText('Condiciones ficticias v1');

    expect(screen.getAllByRole('button').map((button) => button.textContent)).toEqual([
      'Aceptar',
      'Cerrar sesión',
    ]);
    expect(getUserMedia).not.toHaveBeenCalled();
  });

  it('[BIO-013] al aceptar envía la versión con X-CSRF-Token', async () => {
    const { sent, body, navigate } = setup({ ...pending, [ACCEPT]: [noContent] });
    await screen.findByText('Condiciones ficticias v1');

    press(/aceptar/i);

    expect(await screen.findByText(/registro del rostro/i)).toBeInTheDocument();
    expect(body(ACCEPT)).toEqual({ version: 'v1' });
    expect(new Headers(sent(ACCEPT)[0]?.init.headers).get('X-CSRF-Token')).toBe(CSRF);
    expect(screen.queryByRole('button', { name: /aceptar/i })).not.toBeInTheDocument();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[BIO-013] si la versión cambió vuelve a mostrar las condiciones vigentes', async () => {
    setup({
      'GET /bff/session': [pendingSession],
      [CONDITIONS]: [conditions('v1'), conditions('v1'), conditions('v2')],
      [ACCEPT]: [error(400, 'solicitud_invalida')],
    });
    await screen.findByText(/condiciones ficticias/i);

    press(/aceptar/i);

    expect(await screen.findByText('Condiciones ficticias v2')).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent(/no se pudo registrar/i);
  });

  it('[BIO-013] un 401 en las condiciones termina la sesión y vuelve al login', async () => {
    const tab = otherTab();
    setup({
      'GET /bff/session': [pendingSession],
      [CONDITIONS]: [error(401, 'no_autenticado')],
    });

    await waitFor(() =>
      expect(tab.received).toContainEqual({ type: 'session:ended', reason: 'expired' }),
    );
    // Only now: the login form is also on screen before the start-up check answers.
    expect(await screen.findByLabelText(/correo/i)).toBeInTheDocument();
  });
});

describe('primer ingreso: almacenamiento', () => {
  it('[SES-002] no guarda contraseñas ni el secreto en el navegador', async () => {
    const write = vi.spyOn(Storage.prototype, 'setItem');
    setup({
      ...temporaryLogin,
      [CHANGE]: [nextFactor('CONFIGURAR_TOTP')],
      [SETUP]: [provisioning],
      ...sessionAfterConfirmation(),
      [CONDITIONS]: [conditions()],
    });

    signIn();
    await changePassword();
    await confirmCode();
    await screen.findByText('Condiciones ficticias v1');

    expect(write).not.toHaveBeenCalled();
    expect(document.cookie).toBe('');
    write.mockRestore();
  });
});
