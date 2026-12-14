// mf-sso's own adapter for the BFF (contracts/shell-api.md, per-route exception).
// Only /bff/auth/* and /bff/session, same-origin cookie, nothing persisted (R1).
import type { Rol } from '@tesis/shell-contract';
import { authFetch, endSession, rememberCsrfToken, SessionEndedError } from './session';

export type NextFactor = 'FACE' | 'TOTP' | 'CAMBIO_PASSWORD' | 'CONFIGURAR_TOTP';

type SessionState = {
  estado: 'ACTIVA' | 'PENDIENTE_ENROLAMIENTO';
  roles: Rol[];
  csrfToken: string;
};

export type Conditions = { version: string; texto: string };

/** `rejected` is a 401 and `invalid` a 400; any other non-success is `unavailable` (R14). */
export type Failure = 'rejected' | 'invalid' | 'unavailable';

type Result<T> = { ok: true; value: T } | { ok: false; failure: Failure };

const UNAVAILABLE = { ok: false, failure: 'unavailable' } as const;

async function request<T>(
  url: string,
  init: RequestInit,
  expected: number,
  read: (response: Response) => Promise<T>,
  send: typeof authFetch = (input, options) => fetch(input, { ...options, credentials: 'include' }),
): Promise<Result<T>> {
  try {
    const response = await send(url, init);
    if (response.status === 401) return { ok: false, failure: 'rejected' };
    if (response.status === 400) return { ok: false, failure: 'invalid' };
    if (response.status !== expected) return UNAVAILABLE;
    return { ok: true, value: await read(response) };
  } catch (error) {
    return error instanceof SessionEndedError ? { ok: false, failure: 'rejected' } : UNAVAILABLE;
  }
}

// The bff requires this Content-Type on every state-changing request, even without a body.
const post = (body?: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body),
});

const readNextFactor = async (response: Response) => {
  const body = (await response.json()) as { siguiente_factor: NextFactor };
  return body.siguiente_factor;
};

const nothing = async () => null;

const readSession = async (response: Response) => {
  const body = (await response.json()) as SessionState;
  rememberCsrfToken(body.csrfToken);
  return body.estado;
};

export const loginWithPassword = (email: string, password: string) =>
  request('/bff/auth/password', post({ email, password }), 200, readNextFactor);

export const verifyTotp = (codigo: string) =>
  request('/bff/auth/totp', post({ codigo }), 204, nothing);

export const changePassword = (current: string, next: string) =>
  request(
    '/bff/auth/password/cambio',
    post({ password_actual: current, password_nueva: next }),
    200,
    readNextFactor,
  );

/** The provisional secret is returned to the caller and kept nowhere else. */
export const setupTotp = () =>
  request('/bff/auth/totp/configuracion', post(), 200, async (response) => {
    const body = (await response.json()) as { otpauth_uri: string };
    return body.otpauth_uri;
  });

export const confirmTotp = (codigo: string) =>
  request('/bff/auth/totp/configuracion/confirmacion', post({ codigo }), 204, nothing);

/** Start-up check: without a session this 401 is expected, so nothing is published. */
export const probeSession = () => request('/bff/session', { method: 'GET' }, 200, readSession);

export const readSessionState = () =>
  request('/bff/session', { method: 'GET' }, 200, readSession, authFetch);

export const readConditions = () =>
  request(
    '/bff/auth/condiciones',
    { method: 'GET' },
    200,
    async (response) => (await response.json()) as Conditions,
    authFetch,
  );

export const acceptConditions = (version: string) =>
  request('/bff/auth/condiciones/aceptacion', post({ version }), 204, nothing, authFetch);

export const logout = () =>
  request(
    '/bff/auth/logout',
    post(),
    204,
    async () => {
      endSession('logout');
      return null;
    },
    authFetch,
  );
