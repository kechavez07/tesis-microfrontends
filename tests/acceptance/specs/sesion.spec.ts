import type { Page } from '@playwright/test';
import { test, expect } from '../support/fixtures';
import { ADMIN_EMAIL, apiContext, browserContext, newUser, signIn } from '../support/session';
import { authEvents } from '../support/ui';

// Pruebas de aceptación de la capacidad "sesion".
// Fuente: openspec/specs/sesion/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.
// [SES-001] lives in primer-ingreso.spec.ts (one shared first login).
// [SES-015] lives in primer-ingreso.spec.ts (one shared first login).

const MODULES = ['admin', 'academico', 'biblioteca'];
const JWT = /eyJ[\w-]+\.[\w-]+\.[\w-]*/;

/** Everything a script of the page can read, including every IndexedDB record. */
const storageOf = (page: Page) =>
  page.evaluate(async () => {
    const records: unknown[] = [];
    for (const { name } of await indexedDB.databases()) {
      const db = await new Promise<IDBDatabase>((resolve, reject) => {
        const open = indexedDB.open(name!);
        open.onsuccess = () => resolve(open.result);
        open.onerror = () => reject(open.error);
      });
      for (const store of Array.from(db.objectStoreNames)) {
        const all = db.transaction(store).objectStore(store).getAll();
        records.push(await new Promise((resolve) => (all.onsuccess = () => resolve(all.result))));
      }
      db.close();
    }
    return JSON.stringify([{ ...localStorage }, { ...sessionStorage }, records, document.cookie]);
  });

test.describe('sesion', () => {
  test('[SES-002] Ningún token en almacenamiento del navegador', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión activa navegando por los cuatro MFE
    // No role sees the four: a student covers three of them and the administrator the fourth.
    const student = await newUser(playwright, browser, baseURL!);
    const admin = await signIn(playwright, browser, baseURL!, ADMIN_EMAIL);
    const tours = [
      { session: student, routes: [['/sso/', 'h1'], ['/academico', 'mf-academico h1'], ['/biblioteca', 'mf-biblioteca h1']] },
      { session: admin, routes: [['/admin', 'table']] },
    ];
    for (const { session, routes } of tours) {
      const page = await session.page(browser);
      const { cookies } = await session.api.storageState();
      const sid = cookies.find((c) => c.name === '__Host-sid')!.value;
      for (const [route, ready] of routes) {
        await page.goto(route);
        await expect(page.locator(ready).first(), route).toBeVisible();
        // THEN ningún almacenamiento contiene un JWT ni el identificador de sesión
        const stored = await storageOf(page);
        expect(stored, route).not.toMatch(JWT);
        expect(stored, route).not.toContain(sid);
      }
    }
  });

  test('[SES-004] Falta de token CSRF devuelve 403', async ({ playwright, browser, baseURL }) => {
    const user = await newUser(playwright, browser, baseURL!);
    const query = { query: '{ __typename }' };
    // WHEN una petición `POST /graphql/<módulo>` con cookie válida no incluye `X-CSRF-Token`
    for (const module of MODULES) {
      const response = await user.api.post(`/graphql/${module}`, { data: query });
      // THEN responde 403 y no llama a ningún servicio (the bff answers, not the domain service)
      expect(response.status(), module).toBe(403);
      expect(await response.json(), module).toEqual({ error: 'prohibido' });
    }
    // Control: the same request with the token gets through.
    const { data } = await user.graphql('academico', query.query);
    expect(data.__typename).toBe('Query');
  });

  test('[SES-008] Revocación por administrador', async ({ playwright, browser, baseURL }) => {
    const user = await newUser(playwright, browser, baseURL!);
    const admin = await signIn(playwright, browser, baseURL!, ADMIN_EMAIL);
    expect((await user.api.get('/bff/session')).status()).toBe(200);

    // WHEN un ADMIN revoca las sesiones de un usuario. A role change is one of the two operations
    // that do it (the other is deactivation, ADM-006).
    const changed = await admin.graphql(
      'admin',
      'mutation ($id: ID!) { cambiarRol(usuarioId: $id, rol: DOCENTE) { rol } }',
      { id: user.usuarioId },
    );
    expect(changed.data.cambiarRol.rol).toBe('DOCENTE');

    // THEN la siguiente petición de ese usuario recibe 401
    expect((await user.api.get('/bff/session')).status()).toBe(401);
    // AND `sesion.motivo_revocacion` queda registrado: internal, covered by
    // services/auth-svc/tests/integration/test_admin_users_db.py ([ADM-005], [ADM-006]).
  });

  test('[SES-009] Logout cierra todas las pestañas', async ({ playwright, browser, baseURL }) => {
    // GIVEN dos pestañas abiertas con sesión activa
    const user = await newUser(playwright, browser, baseURL!);
    const context = await browserContext(browser, user.api, baseURL!);
    const first = await context.newPage();
    const second = await context.newPage();
    for (const page of [first, second]) {
      await page.goto('/academico');
      await expect(page.locator('mf-academico')).toContainText('Usuario Sintético');
    }

    // WHEN el usuario cierra sesión en una
    await first.getByRole('button', { name: 'Cerrar sesión' }).click();

    // THEN la otra limpia su estado y redirige a `/sso` sin recargar manualmente
    await expect(second).toHaveURL(/\/sso\/?$/);
    await expect(second.getByText('Usuario Sintético')).toHaveCount(0);
    await context.close();
  });

  test('[SES-010] Un 401 en cualquier MFE termina la sesión en la UI', async ({ playwright, browser, baseURL }) => {
    const cases = [
      {
        route: '/academico',
        ready: 'mf-academico h1',
        act: async (page: Page) => page.getByRole('link', { name: 'Mis calificaciones' }).click(),
      },
      {
        route: '/biblioteca',
        ready: 'mf-biblioteca h1',
        act: async (page: Page) => {
          await page.getByRole('searchbox', { name: 'Título o autor' }).fill('sintético');
          await page.getByRole('button', { name: 'Buscar' }).click();
        },
      },
      {
        route: '/admin',
        ready: 'table',
        act: async (page: Page) => {
          const form = page.getByRole('form', { name: 'Crear usuario' });
          await form.getByLabel('Correo').fill('zz.ses010@universidad.test');
          await form.getByLabel('Nombre completo').fill('Usuario Sintético');
          await form.getByLabel('Rol').selectOption('ADMIN');
          await form.getByRole('button', { name: 'Crear' }).click();
        },
      },
    ];
    for (const { route, ready, act } of cases) {
      const session =
        route === '/admin'
          ? await signIn(playwright, browser, baseURL!, ADMIN_EMAIL)
          : await newUser(playwright, browser, baseURL!);
      const context = await browserContext(browser, session.api, baseURL!);
      const page = await context.newPage();
      await page.goto(route);
      await expect(page.locator(ready).first(), route).toBeVisible();
      // Another MFE open in a second tab, and a listener of the channel.
      const other = await context.newPage();
      await other.goto(route === '/admin' ? '/admin' : '/academico');
      await expect(other.locator(route === '/admin' ? 'table' : 'mf-academico h1'), route).toBeVisible();
      const events = await authEvents(context);

      // The session ends on the server, so the next request of the module gets 401.
      const logout = await session.api.post('/bff/auth/logout', {
        headers: { 'x-csrf-token': session.csrf },
        data: {},
      });
      expect(logout.status(), route).toBe(204);
      // WHEN cualquier MFE recibe 401 del `bff`
      const rejected = page.waitForResponse((r) => r.status() === 401);
      await act(page);
      await rejected;

      // THEN se publica `session:ended`
      await expect.poll(() => events, route).toContain('session:ended');
      // AND todos los MFE limpian su caché y la pestaña que recibió el 401 termina en `/sso`
      await expect(page, route).toHaveURL(/\/sso\/?$/);
      await expect(other, route).toHaveURL(/\/sso\/?$/);
      await context.close();
    }
  });

  test('[SES-011] Logout invalida la cookie de inmediato', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión ACTIVA con `__Host-sid` y `X-CSRF-Token` válidos
    const user = await newUser(playwright, browser, baseURL!);
    const { cookies } = await user.api.storageState();
    const sid = cookies.find((c) => c.name === '__Host-sid')!.value;

    // WHEN envía `POST /bff/auth/logout`
    const logout = await user.api.post('/bff/auth/logout', {
      headers: { 'x-csrf-token': user.csrf },
      data: {},
    });

    // THEN recibe 204 con `Set-Cookie: __Host-sid=; Max-Age=0` y los atributos
    expect(logout.status()).toBe(204);
    const cookie = logout
      .headersArray()
      .find((h) => h.name.toLowerCase() === 'set-cookie' && h.value.startsWith('__Host-sid='))!.value;
    const [pair, ...attributes] = cookie.split(';').map((part) => part.trim());
    expect(pair).toBe('__Host-sid=');
    expect(attributes).toEqual(
      expect.arrayContaining(['Max-Age=0', 'HttpOnly', 'Secure', 'SameSite=Strict', 'Path=/']),
    );

    // AND una petición posterior con la cookie anterior recibe 401
    const stale = await apiContext(playwright, baseURL!);
    const headers = { cookie: `__Host-sid=${sid}`, 'x-csrf-token': user.csrf };
    expect((await stale.get('/bff/session', { headers })).status()).toBe(401);
    for (const module of MODULES) {
      const response = await stale.post(`/graphql/${module}`, {
        headers,
        data: { query: '{ __typename }' },
      });
      expect(response.status(), module).toBe(401);
    }
  });
});
