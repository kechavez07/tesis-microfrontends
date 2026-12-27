import { createHash, createHmac, randomBytes, randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import type { APIRequestContext, Browser, Page, PlaywrightWorkerArgs } from '@playwright/test';
import { expect } from './fixtures';
import { totpCode } from './totp';
import { seedPassword } from './users';

// Reaches an ACTIVA session through the public API only. It needs the test comparator of bio-svc
// (stage runtime-ci, services/bio-svc/tests/fakes): it accepts synthetic frames, matches identical
// bytes and tells different ones apart (1:N uniqueness).

export const email = (localPart: string) => `${localPart}@universidad.test`;

export const ADMIN_EMAIL = email('admin'); // created by `crear_admin`, not a seed

function secret(variable: string): string {
  const file = process.env[variable];
  if (!file) throw new Error(`${variable} is not set`);
  return readFileSync(file, 'utf8').trim();
}

const initialPassword = (account: string) =>
  account === ADMIN_EMAIL ? secret('ADMIN_PASSWORD_INICIAL_FILE') : seedPassword();

/**
 * Password each account gets on its first login. Derived from the secret, so any worker can sign in
 * again without storing it.
 */
export const ownPassword = (account: string) =>
  createHmac('sha256', initialPassword(account)).update(account).digest('base64url');

export type Session = {
  api: APIRequestContext;
  csrf: string;
  usuarioId: string;
  /** A browser page holding this session. */
  page: (browser: Browser) => Promise<Page>;
  graphql: (
    module: 'admin' | 'academico' | 'biblioteca',
    query: string,
    variables?: Record<string, unknown>,
  ) => Promise<{ data?: any; errors?: { extensions?: { code?: string } }[] }>;
};

/** One flat colour per account: the test comparator tells accounts apart by their pixels. */
export const colourOf = (account: string) =>
  `#${createHash('sha256').update(account).digest('hex').slice(0, 6)}`;

/** A flat JPEG whose colour depends on the account: never a face. */
export async function syntheticFrame(browser: Browser, account: string): Promise<Buffer> {
  const page = await browser.newPage();
  const url = await page.evaluate((fill) => {
    const canvas = Object.assign(document.createElement('canvas'), { width: 640, height: 480 });
    const context = canvas.getContext('2d')!;
    context.fillStyle = fill;
    context.fillRect(0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg');
  }, colourOf(account));
  await page.close();
  return Buffer.from(url.split(',')[1], 'base64');
}

/** An API client of its own cookie jar, sending `Origin` as a browser would. */
export const apiContext = (playwright: PlaywrightWorkerArgs['playwright'], baseURL: string) =>
  playwright.request.newContext({
    baseURL,
    ignoreHTTPSErrors: true,
    extraHTTPHeaders: { origin: new URL(baseURL).origin },
  });

/** A multipart capture: the given nonce and three copies of the frame. */
export function captureForm(challengeId: string, nonce: string, frame: Buffer) {
  const form = new FormData();
  form.append('challenge_id', challengeId);
  form.append('nonce', nonce);
  for (let i = 0; i < 3; i++) {
    form.append('frames', new Blob([new Uint8Array(frame)], { type: 'image/jpeg' }), 'frame.jpg');
  }
  return form;
}

/** Sends a face capture for a challenge just issued by `challengePath`. */
export async function sendCapture(
  api: APIRequestContext,
  challengePath: string,
  capturePath: string,
  frame: Buffer,
  headers: Record<string, string>,
) {
  const challenge = await api.post(challengePath, { headers, data: {} });
  expect(challenge.status()).toBe(201);
  const { challenge_id, nonce } = await challenge.json();
  return api.post(capturePath, { headers, multipart: captureForm(challenge_id, nonce, frame) });
}

export const sessionOf = async (api: APIRequestContext) => {
  const response = await api.get('/bff/session');
  expect(response.status()).toBe(200);
  // Shape of `Sesion` in contracts/openapi/bff-auth.yaml.
  return (await response.json()) as {
    csrfToken: string;
    estado: 'ACTIVA' | 'PENDIENTE_ENROLAMIENTO';
    perfil: { usuarioId: string; nombre: string };
    roles: string[];
  };
};

export const csrfHeaders = async (api: APIRequestContext) => ({
  'x-csrf-token': (await sessionOf(api)).csrfToken,
});

/** First login up to PENDIENTE_ENROLAMIENTO: password change and first TOTP (AUT-021). */
async function firstLogin(api: APIRequestContext, account: string, initial: string, next: string) {
  const login = await api.post('/bff/auth/password', {
    data: { email: account, password: initial },
  });
  expect(await login.json()).toEqual({ siguiente_factor: 'CAMBIO_PASSWORD' });
  const change = await api.post('/bff/auth/password/cambio', {
    data: { password_actual: initial, password_nueva: next },
  });
  expect(change.ok()).toBe(true);
  const setup = await api.post('/bff/auth/totp/configuracion', { data: {} });
  const { otpauth_uri } = (await setup.json()) as { otpauth_uri: string };
  const confirmation = await api.post('/bff/auth/totp/configuracion/confirmacion', {
    data: { codigo: totpCode(otpauth_uri) },
  });
  expect(confirmation.status()).toBe(204);
  return otpauth_uri;
}

export async function acceptConditions(api: APIRequestContext) {
  const headers = await csrfHeaders(api);
  const { version } = await (await api.get('/bff/auth/condiciones')).json();
  const accepted = await api.post('/bff/auth/condiciones/aceptacion', { headers, data: { version } });
  expect(accepted.status()).toBe(204);
}

/** Consent and face enrolment: the session becomes ACTIVA (SES-018). */
export async function enrol(api: APIRequestContext, frame: Buffer) {
  await acceptConditions(api);
  const enrolled = await sendCapture(
    api, '/bff/auth/face/enroll/challenge', '/bff/auth/face/enroll', frame, await csrfHeaders(api),
  );
  expect(enrolled.status()).toBe(201);
}

/** Password and face, for an account already enrolled with `frame`. */
export async function faceLogin(
  api: APIRequestContext,
  account: string,
  password: string,
  frame: Buffer,
) {
  const login = await api.post('/bff/auth/password', { data: { email: account, password } });
  expect(await login.json()).toEqual({ siguiente_factor: 'FACE' });
  const verified = await sendCapture(
    api, '/bff/auth/face/challenge', '/bff/auth/face/verify', frame, {},
  );
  expect(verified.status()).toBe(204);
  return verified;
}

/** A browser context holding the session of `api`. */
export async function browserContext(browser: Browser, api: APIRequestContext, baseURL: string) {
  return browser.newContext({
    baseURL,
    ignoreHTTPSErrors: true,
    storageState: await api.storageState(),
  });
}

async function activeSession(
  api: APIRequestContext,
  baseURL: string,
): Promise<Session> {
  const { csrfToken: csrf, estado, perfil } = await sessionOf(api);
  expect(estado).toBe('ACTIVA');
  return {
    api,
    csrf,
    usuarioId: perfil.usuarioId,
    page: async (from) => (await browserContext(from, api, baseURL)).newPage(),
    graphql: async (module, query, variables) => {
      const response = await api.post(`/graphql/${module}`, {
        headers: { 'x-csrf-token': csrf },
        data: { query, variables },
      });
      expect(response.status()).toBe(200);
      return response.json();
    },
  };
}

/** An ACTIVA session of a seed account or the administrator, onboarding it on a fresh database. */
export async function signIn(
  playwright: PlaywrightWorkerArgs['playwright'],
  browser: Browser,
  baseURL: string,
  account: string,
): Promise<Session> {
  const api = await apiContext(playwright, baseURL);
  const frame = await syntheticFrame(browser, account);
  const login = await api.post('/bff/auth/password', {
    data: { email: account, password: ownPassword(account) },
  });
  if (login.ok()) {
    expect(await login.json()).toEqual({ siguiente_factor: 'FACE' });
    const verified = await sendCapture(
      api, '/bff/auth/face/challenge', '/bff/auth/face/verify', frame, {},
    );
    expect(verified.status()).toBe(204);
  } else {
    await firstLogin(api, account, initialPassword(account), ownPassword(account));
    await enrol(api, frame);
  }
  return activeSession(api, baseURL);
}

export type Role = 'ESTUDIANTE' | 'DOCENTE' | 'ADMIN';

/** A synthetic account created by the administrator, still with its temporary password. */
export async function newAccount(
  playwright: PlaywrightWorkerArgs['playwright'],
  browser: Browser,
  baseURL: string,
  role: Role = 'ESTUDIANTE',
) {
  const admin = await signIn(playwright, browser, baseURL, ADMIN_EMAIL);
  // `zz.` sorts after the seeds, so the first page of the user list keeps them (ADM-001).
  const account = email(`zz.${randomUUID()}`);
  const { data } = await admin.graphql(
    'admin',
    'mutation ($entrada: EntradaUsuario!) { crearUsuario(entrada: $entrada) { usuario { id } passwordTemporal } }',
    { entrada: { email: account, nombreCompleto: 'Usuario Sintético', rol: role } },
  );
  await admin.api.dispose();
  return {
    email: account,
    usuarioId: data.crearUsuario.usuario.id as string,
    temporaryPassword: data.crearUsuario.passwordTemporal as string,
    password: randomBytes(24).toString('base64url'),
    frame: await syntheticFrame(browser, account),
  };
}

/** A new account past its first TOTP: PENDIENTE_ENROLAMIENTO, without consent. */
export async function newPendingUser(
  playwright: PlaywrightWorkerArgs['playwright'],
  browser: Browser,
  baseURL: string,
  role: Role = 'ESTUDIANTE',
) {
  const account = await newAccount(playwright, browser, baseURL, role);
  const api = await apiContext(playwright, baseURL);
  const otpauthUri = await firstLogin(api, account.email, account.temporaryPassword, account.password);
  return { ...account, api, otpauthUri };
}

/**
 * A new account enrolled and ACTIVA. Tests that change their user (logout, revocation, role) use
 * one of these, so the seed accounts stay as other tests expect them.
 */
export async function newUser(
  playwright: PlaywrightWorkerArgs['playwright'],
  browser: Browser,
  baseURL: string,
  role: Role = 'ESTUDIANTE',
) {
  const pending = await newPendingUser(playwright, browser, baseURL, role);
  await enrol(pending.api, pending.frame);
  return { ...pending, ...(await activeSession(pending.api, baseURL)), usuarioId: pending.usuarioId };
}
