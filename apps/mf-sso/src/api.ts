// mf-sso's own adapter for the BFF (contracts/shell-api.md, per-route exception).
// Only /bff/auth/* and /bff/session, same-origin cookie, nothing persisted (R1).
import type { Rol } from '@tesis/shell-contract';

export type NextFactor = 'FACE' | 'TOTP' | 'CAMBIO_PASSWORD' | 'CONFIGURAR_TOTP';

type SessionState = {
  estado: 'ACTIVA' | 'PENDIENTE_ENROLAMIENTO';
  roles: Rol[];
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
): Promise<Result<T>> {
  try {
    const response = await fetch(url, { ...init, credentials: 'include' });
    if (response.status === 401) return { ok: false, failure: 'rejected' };
    if (response.status !== expected) return UNAVAILABLE;
    return { ok: true, value: await read(response) };
  } catch {
    return UNAVAILABLE;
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
  request('/bff/session', { method: 'GET' }, 200, async (response) => {
    const body = (await response.json()) as SessionState;
    return body.estado;
  });
