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

/** `rejected` is a 401; anything else that is not a success is `unavailable` (R14). */
export type Failure = 'rejected' | 'unavailable';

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
    if (response.status !== expected) return UNAVAILABLE;
    return { ok: true, value: await read(response) };
  } catch (error) {
    return error instanceof SessionEndedError ? { ok: false, failure: 'rejected' } : UNAVAILABLE;
  }
}

const jsonPost = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

export const loginWithPassword = (email: string, password: string) =>
  request('/bff/auth/password', jsonPost({ email, password }), 200, async (response) => {
    const body = (await response.json()) as { siguiente_factor: NextFactor };
    return body.siguiente_factor;
  });

export const verifyTotp = (codigo: string) =>
  request('/bff/auth/totp', jsonPost({ codigo }), 204, async () => null);

export const readSessionState = () =>
  request(
    '/bff/session',
    { method: 'GET' },
    200,
    async (response) => {
      const body = (await response.json()) as SessionState;
      rememberCsrfToken(body.csrfToken);
      return body.estado;
    },
    authFetch,
  );

export const logout = () =>
  request(
    '/bff/auth/logout',
    { method: 'POST' },
    204,
    async () => {
      endSession('logout');
      return null;
    },
    authFetch,
  );
