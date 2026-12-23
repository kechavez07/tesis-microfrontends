import { createHash, createHmac } from 'node:crypto';
import { readFileSync } from 'node:fs';
import type { APIRequestContext, Browser, Page, PlaywrightWorkerArgs } from '@playwright/test';
import { expect } from './fixtures';
import { totpCode } from './totp';
import { seedPassword } from './users';

// Reaches an ACTIVA session through the public API only. It needs the test comparator of bio-svc
// (stage runtime-ci, services/bio-svc/tests/fakes), which does not exist yet. That comparator must
// accept synthetic frames, match identical bytes and tell different ones apart (1:N uniqueness).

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

/** A flat JPEG whose colour depends on the account: never a face. */
async function syntheticFrame(browser: Browser, account: string): Promise<Buffer> {
  const colour = `#${createHash('sha256').update(account).digest('hex').slice(0, 6)}`;
  const page = await browser.newPage();
  const url = await page.evaluate((fill) => {
    const canvas = Object.assign(document.createElement('canvas'), { width: 640, height: 480 });
    const context = canvas.getContext('2d')!;
    context.fillStyle = fill;
    context.fillRect(0, 0, canvas.width, canvas.height);
    return canvas.toDataURL('image/jpeg');
  }, colour);
  await page.close();
  return Buffer.from(url.split(',')[1], 'base64');
}

/** Sends a face capture for a challenge just issued by `challengePath`. */
async function sendCapture(
  api: APIRequestContext,
  challengePath: string,
  capturePath: string,
  frame: Buffer,
  headers: Record<string, string>,
) {
  const challenge = await api.post(challengePath, { headers, data: {} });
  expect(challenge.status()).toBe(201);
  const { challenge_id, nonce } = await challenge.json();
  const form = new FormData();
  form.append('challenge_id', challenge_id);
  form.append('nonce', nonce);
  for (let i = 0; i < 3; i++) {
    form.append('frames', new Blob([new Uint8Array(frame)], { type: 'image/jpeg' }), 'frame.jpg');
  }
  return api.post(capturePath, { headers, multipart: form });
}

const csrfOf = async (api: APIRequestContext) => {
  const response = await api.get('/bff/session');
  expect(response.status()).toBe(200);
  return (await response.json()) as { csrfToken: string; usuario: { id: string } };
};

/** First login: password change, TOTP, consent and face enrolment (AUT-015, AUT-021, SES-018). */
async function onboard(api: APIRequestContext, account: string, frame: Buffer) {
  const login = await api.post('/bff/auth/password', {
    data: { email: account, password: initialPassword(account) },
  });
  expect(await login.json()).toEqual({ siguiente_factor: 'CAMBIO_PASSWORD' });
  const change = await api.post('/bff/auth/password/cambio', {
    data: { password_actual: initialPassword(account), password_nueva: ownPassword(account) },
  });
  expect(change.ok()).toBe(true);
  const setup = await api.post('/bff/auth/totp/configuracion', { data: {} });
  const { otpauth_uri } = await setup.json();
  const confirmation = await api.post('/bff/auth/totp/configuracion/confirmacion', {
    data: { codigo: totpCode(otpauth_uri) },
  });
  expect(confirmation.status()).toBe(204);

  const headers = { 'x-csrf-token': (await csrfOf(api)).csrfToken };
  const { version } = await (await api.get('/bff/auth/condiciones')).json();
  const accepted = await api.post('/bff/auth/condiciones/aceptacion', { headers, data: { version } });
  expect(accepted.status()).toBe(204);
  const enrolled = await sendCapture(
    api, '/bff/auth/face/enroll/challenge', '/bff/auth/face/enroll', frame, headers,
  );
  expect(enrolled.status()).toBe(201);
}

/** An ACTIVA session of `account`, onboarding it first if the database is fresh. */
export async function signIn(
  playwright: PlaywrightWorkerArgs['playwright'],
  browser: Browser,
  baseURL: string,
  account: string,
): Promise<Session> {
  const api = await playwright.request.newContext({
    baseURL,
    ignoreHTTPSErrors: true,
    extraHTTPHeaders: { origin: new URL(baseURL).origin },
  });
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
    await onboard(api, account, frame);
  }

  const { csrfToken: csrf, usuario } = await csrfOf(api);
  return {
    api,
    csrf,
    usuarioId: usuario.id,
    page: async (from) => {
      const context = await from.newContext({
        baseURL,
        ignoreHTTPSErrors: true,
        storageState: await api.storageState(),
      });
      return context.newPage();
    },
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
