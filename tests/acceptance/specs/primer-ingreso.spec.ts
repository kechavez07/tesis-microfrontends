import { randomBytes, randomUUID } from 'node:crypto';
import type { APIRequestContext, APIResponse, Browser, Page } from '@playwright/test';
import { test, expect } from '../support/fixtures';
import { totpCode } from '../support/totp';
import { SEED_EMAIL, seedPassword } from '../support/users';

// Scenarios of several capabilities that share one real first login: temporary password, first TOTP
// and pending enrolment. No user can reach an ACTIVA session yet (bio-svc has no models), so this
// is the furthest state the public API gives. One seed account, so the tests run in order.
// It changes the account: like AUT-014, it needs a fresh database.

const OPERATIONS = {
  admin: '{ usuarios { total } }',
  academico: '{ misCalificaciones { nota } }',
  biblioteca: '{ libros { total } }',
};

const setCookies = (response: APIResponse) =>
  response.headersArray().filter((h) => h.name.toLowerCase() === 'set-cookie').map((h) => h.value);

function parseCookie(header: string) {
  const [pair, ...attributes] = header.split(';').map((part) => part.trim());
  const [name, ...value] = pair.split('=');
  return { name, value: value.join('='), attributes: attributes.sort() };
}

test.describe('primer ingreso', () => {
  // A retry would meet the account already onboarded.
  test.describe.configure({ mode: 'serial', retries: 0 });

  const newPassword = randomBytes(24).toString('base64url');
  let openContext: () => Promise<APIRequestContext>;
  let user: APIRequestContext; // first login: ends in PENDIENTE_ENROLAMIENTO
  let relogin: APIRequestContext; // second login, with TOTP
  let otpauthUri: string;
  let confirmation: APIResponse;
  let presessionValue: string;

  test.beforeAll(async ({ playwright }, workerInfo) => {
    const baseURL = workerInfo.project.use.baseURL!;
    openContext = () =>
      playwright.request.newContext({
        baseURL,
        ignoreHTTPSErrors: true,
        extraHTTPHeaders: { origin: new URL(baseURL).origin },
      });
    user = await openContext();
    relogin = await openContext();
  });

  test.afterAll(async () => {
    await user?.dispose();
    await relogin?.dispose();
  });

  const csrfOf = async (context: APIRequestContext) =>
    (await (await context.get('/bff/session')).json()).csrfToken as string;

  /** A browser page holding the pending session. */
  async function pendingPage(browser: Browser, baseURL: string) {
    const context = await browser.newContext({
      baseURL,
      ignoreHTTPSErrors: true,
      storageState: await user.storageState(),
    });
    return { context, page: await context.newPage() };
  }

  const graphql = (context: APIRequestContext, module: string, query: string, csrf: string) =>
    context.post(`/graphql/${module}`, { headers: { 'x-csrf-token': csrf }, data: { query } });

  test('[AUT-021] Confirmar el primer TOTP da una sesión pendiente de enrolamiento', async () => {
    const email = SEED_EMAIL.firstLogin;
    const login = await user.post('/bff/auth/password', {
      data: { email, password: seedPassword() },
    });
    expect(await login.json()).toEqual({ siguiente_factor: 'CAMBIO_PASSWORD' });
    presessionValue = parseCookie(setCookies(login)[0]).value;
    const change = await user.post('/bff/auth/password/cambio', {
      data: { password_actual: seedPassword(), password_nueva: newPassword },
    });
    expect(await change.json()).toEqual({ siguiente_factor: 'CONFIGURAR_TOTP' });
    const setup = await user.post('/bff/auth/totp/configuracion', { data: {} });
    expect(setup.status()).toBe(200);
    otpauthUri = (await setup.json()).otpauth_uri;

    confirmation = await user.post('/bff/auth/totp/configuracion/confirmacion', {
      data: { codigo: totpCode(otpauthUri) },
    });

    expect(confirmation.status()).toBe(204);
    expect(await confirmation.text()).toBe('');
    const cookies = setCookies(confirmation).map(parseCookie);
    expect(cookies.map((c) => c.name).sort()).toEqual(['__Host-presid', '__Host-sid']);
    expect(cookies.find((c) => c.name === '__Host-presid')!.attributes).toContain('Max-Age=0');

    const session = await user.get('/bff/session');
    expect(session.status()).toBe(200);
    expect((await session.json()).estado).toBe('PENDIENTE_ENROLAMIENTO');
    // `user_sessions:{U}` is Redis state, covered below the browser (bff integration tests).

    const stale = await openContext();
    const replay = await stale.post('/bff/auth/totp/configuracion/confirmacion', {
      headers: { cookie: `__Host-presid=${presessionValue}` },
      data: { codigo: totpCode(otpauthUri, 1) },
    });
    expect(replay.status()).toBe(401);
    await stale.dispose();
  });

  test('[SES-001] Atributos de la cookie de sesión', async () => {
    const sid = setCookies(confirmation).map(parseCookie).find((c) => c.name === '__Host-sid')!;
    expect(sid.value).not.toBe('');
    // Exact list: it also rules out `Domain`.
    expect(sid.attributes).toEqual(['HttpOnly', 'Path=/', 'SameSite=Strict', 'Secure']);
  });

  test('[SES-015] GraphQL responde 403 en PENDIENTE_ENROLAMIENTO', async () => {
    const csrf = await csrfOf(user);
    for (const [module, query] of Object.entries(OPERATIONS)) {
      const response = await graphql(user, module, query, csrf);
      expect(response.status(), module).toBe(403);
      expect(await response.json(), module).toEqual({ error: 'prohibido' });
    }
    const after = await user.get('/bff/session');
    expect(after.status()).toBe(200);
    expect((await after.json()).estado).toBe('PENDIENTE_ENROLAMIENTO');
  });

  test('[FE-008] El shell lleva a /sso una sesión pendiente de enrolamiento', async ({ browser, baseURL }) => {
    const { context, page } = await pendingPage(browser, baseURL!);
    const forbidden: string[] = [];
    context.on('request', (request) => {
      const { pathname } = new URL(request.url());
      if (/^\/(mf\/(academico|biblioteca)\/|admin|graphql\/)/.test(pathname)) forbidden.push(pathname);
    });
    // A second tab listens, so no event is lost while the first one navigates.
    const ended: string[] = [];
    const listener = await context.newPage();
    await listener.exposeFunction('reportAuth', (type: string) => ended.push(type));
    await listener.goto('/sso/');
    await listener.evaluate(() => {
      new BroadcastChannel('auth').onmessage = (event) =>
        (window as unknown as { reportAuth: (type: string) => void }).reportAuth(event.data.type);
    });

    for (const route of ['/', '/academico', '/biblioteca']) {
      await page.goto(route);
      await expect(page, route).toHaveURL(/\/sso\/?$/);
      await expect(page.getByRole('heading', { name: 'Registro pendiente' })).toBeVisible();
    }

    expect(forbidden).toEqual([]);
    expect(ended).not.toContain('session:ended');
    expect((await page.request.get('/bff/session')).status()).toBe(200);
    await context.close();
  });

  test('[BIO-013] Sin aceptar las condiciones no hay captura ni se continúa', async ({ browser, baseURL }) => {
    const { context, page } = await pendingPage(browser, baseURL!);
    let cameraRequests = 0;
    await page.exposeFunction('reportCamera', () => cameraRequests++);
    await page.addInitScript(() => {
      navigator.mediaDevices.getUserMedia = async () => {
        await (window as unknown as { reportCamera: () => Promise<void> }).reportCamera();
        throw new Error('camera blocked by test');
      };
    });

    await page.goto('/sso/');

    await expect(page.getByRole('button', { name: 'Aceptar' })).toBeVisible();
    await expect(page.getByRole('button')).toHaveText(['Aceptar', 'Cerrar sesión']);
    expect(cameraRequests).toBe(0);

    expect((await (await user.get('/bff/session')).json()).estado).toBe('PENDIENTE_ENROLAMIENTO');
    const csrf = await csrfOf(user);
    for (const [module, query] of Object.entries(OPERATIONS)) {
      expect((await graphql(user, module, query, csrf)).status(), module).toBe(403);
    }

    // Control: accepting does reach the camera, so the zero above is not a blind spy.
    await page.getByRole('button', { name: 'Aceptar' }).click();
    await expect.poll(() => cameraRequests).toBeGreaterThan(0);
    await context.close();
  });

  /** A flat grey JPEG drawn by the browser: it decodes, and there is no face in it (R8). */
  async function syntheticFrame(browser: Browser) {
    const page = await browser.newPage();
    const base64 = await page.evaluate(() => {
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = 64;
      const context = canvas.getContext('2d')!;
      context.fillStyle = 'gray';
      context.fillRect(0, 0, 64, 64);
      return canvas.toDataURL('image/jpeg').split(',')[1];
    });
    await page.close();
    return { name: 'frame.jpg', mimeType: 'image/jpeg', buffer: Buffer.from(base64, 'base64') };
  }

  // It accepts the conditions, so it must run after BIO-013.
  // Not observable here: the 403 for a session without `otp` needs a face login, which no user can
  // do yet (services/auth-svc/tests/unit/test_consent.py), and `bio-db` is out of the browser's reach.
  test('[BIO-012] Enrolamiento sin autenticación se rechaza', async ({ browser }) => {
    const frames = await syntheticFrame(browser);
    const capture = { challenge_id: randomUUID(), nonce: randomBytes(32).toString('base64url'), frames };

    const anonymous = await openContext();
    expect((await anonymous.post('/bff/auth/face/enroll', { multipart: capture })).status()).toBe(401);
    const login = await anonymous.post('/bff/auth/password', {
      data: { email: SEED_EMAIL.firstLogin, password: newPassword },
    });
    expect(setCookies(login).map(parseCookie).map((c) => c.name)).toEqual(['__Host-presid']);
    expect((await anonymous.post('/bff/auth/face/enroll', { multipart: capture })).status()).toBe(401);
    await anonymous.dispose();

    const headers = { 'x-csrf-token': await csrfOf(user) };
    const { version } = await (await user.get('/bff/auth/condiciones')).json();
    const accepted = await user.post('/bff/auth/condiciones/aceptacion', { headers, data: { version } });
    expect(accepted.status()).toBe(204);
    const challenge = await user.post('/bff/auth/face/enroll/challenge', { headers, data: {} });
    expect(challenge.status()).toBe(201);
    const { challenge_id, nonce } = await challenge.json();

    const enrol = () =>
      user.post('/bff/auth/face/enroll', { headers, multipart: { challenge_id, nonce, frames } });
    // 502 while bio-svc has no models; 422 or 201 once something judges the frame.
    expect([201, 422, 502]).toContain((await enrol()).status());
    // Only bio-svc keeps nonces: a 409 on the replay proves the first request reached it.
    expect((await enrol()).status()).toBe(409);
    expect((await (await user.get('/bff/session')).json()).estado).toBe('PENDIENTE_ENROLAMIENTO');
  });

  test('[AUT-007] TOTP válido activa la sesión', async () => {
    const login = await relogin.post('/bff/auth/password', {
      data: { email: SEED_EMAIL.firstLogin, password: newPassword },
    });
    expect(await login.json()).toEqual({ siguiente_factor: 'TOTP' });

    const totp = await relogin.post('/bff/auth/totp', {
      data: { codigo: totpCode(otpauthUri, 1) },
    });

    expect(totp.status()).toBe(204);
    expect(setCookies(totp).map(parseCookie).map((c) => c.name)).toContain('__Host-sid');
    // `amr` is not exposed to the browser. The enrolment challenge is the observable proof: 403 to
    // a session without `pwd` and `otp`. BIO-012 already gave the consent it also requires.
    const enrol = await relogin.post('/bff/auth/face/enroll/challenge', {
      headers: { 'x-csrf-token': await csrfOf(relogin) },
      data: {},
    });
    expect(enrol.status()).toBe(201);
  });
});
