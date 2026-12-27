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

const cookieFetch: typeof authFetch = (input, init) =>
  fetch(input, { ...init, credentials: 'include' });

async function request<T>(
  url: string,
  init: RequestInit,
  expected: number,
  read: (response: Response) => Promise<T>,
  send: typeof authFetch = cookieFetch,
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

export type Challenge = { challenge_id: string; nonce: string; instruccion: string };

export type Capture = Pick<Challenge, 'challenge_id' | 'nonce'> & { frames: Blob[] };

export type FaceFailure =
  | { kind: 'rejected' | 'totp' | 'expired' | 'forbidden' | 'unavailable' }
  | { kind: 'locked'; retryAfter: number | null };

export type FaceResult<T> = { ok: true; value: T } | { ok: false; failure: FaceFailure };

async function faceFailure(response: Response): Promise<FaceFailure> {
  const { status } = response;
  if (status === 401) {
    const body = (await response.json()) as { error?: string; siguiente_factor?: string };
    if (body.error === 'no_autenticado') return { kind: 'expired' };
    // The biometric factor was just disabled (BIO-010).
    return { kind: body.siguiente_factor === 'TOTP' ? 'totp' : 'rejected' };
  }
  if (status === 403) return { kind: 'forbidden' };
  if (status === 429) {
    return { kind: 'locked', retryAfter: Number(response.headers.get('Retry-After')) || null };
  }
  // One generic outcome for every rejected capture: no control is ever named (R14).
  if ([400, 409, 413, 422].includes(status)) return { kind: 'rejected' };
  return { kind: 'unavailable' };
}

async function faceRequest<T>(
  send: typeof authFetch,
  url: string,
  init: RequestInit,
  expected: number,
  read: (response: Response) => Promise<T>,
): Promise<FaceResult<T>> {
  try {
    const response = await send(url, init);
    if (response.status !== expected) return { ok: false, failure: await faceFailure(response) };
    return { ok: true, value: await read(response) };
  } catch (error) {
    const kind = error instanceof SessionEndedError ? 'expired' : 'unavailable';
    return { ok: false, failure: { kind } };
  }
}

const readChallenge = async (response: Response) => (await response.json()) as Challenge;

/** R6: the only request that carries images. The browser sets the multipart boundary. */
function multipart({ challenge_id, nonce, frames }: Capture): RequestInit {
  const body = new FormData();
  body.append('challenge_id', challenge_id);
  body.append('nonce', nonce);
  for (const frame of frames) body.append('frames', frame, 'frame.jpg');
  return { method: 'POST', body };
}

/** Login face factor: still a presession, so a 401 is not the end of a session. */
export const loginChallenge = () =>
  faceRequest(cookieFetch, '/bff/auth/face/challenge', post(), 201, readChallenge);

export const verifyFace = (capture: Capture) =>
  faceRequest(cookieFetch, '/bff/auth/face/verify', multipart(capture), 204, nothing);

export const enrollChallenge = () =>
  faceRequest(authFetch, '/bff/auth/face/enroll/challenge', post(), 201, readChallenge);

export const enrollFace = (capture: Capture) =>
  faceRequest(authFetch, '/bff/auth/face/enroll', multipart(capture), 201, nothing);
