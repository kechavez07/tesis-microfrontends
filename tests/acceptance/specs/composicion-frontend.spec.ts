import type { Page, Request } from '@playwright/test';
import { test, expect } from '../support/fixtures';
import {
  ADMIN_EMAIL,
  browserContext,
  newAccount,
  newPendingUser,
  newUser,
  signIn,
} from '../support/session';
import { authEvents, captureFace, fakeCamera, firstLoginByUi, submitPassword } from '../support/ui';

// Pruebas de aceptación de la capacidad "composicion-frontend".
// Fuente: openspec/specs/composicion-frontend/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.
// [FE-008] lives in primer-ingreso.spec.ts (one shared first login).

const catalogue = (page: Page) =>
  page.locator('mf-biblioteca').getByRole('list', { name: 'Libros' }).getByRole('listitem');

/** Keeps, in the page, the nodes and styles of the document that no module may touch. */
const rememberOutside = (page: Page) =>
  page.evaluate(() => {
    (window as any).__outside = () => [
      ...[...document.body.childNodes].map((node) => ['body', node, ''] as const),
      // The text of a style is compared too: rewriting one is also adding styles.
      ...[...document.head.querySelectorAll('style, link[rel="stylesheet"]')]
        .map((node) => ['head', node, node.textContent ?? ''] as const),
      ...document.adoptedStyleSheets.map((sheet) => ['adopted', sheet, ''] as const),
    ];
    (window as any).__before = (window as any).__outside();
  });

/**
 * The module has an open shadowRoot holding `text` and no child outside it, and the document around
 * the modules is the one `rememberOutside` saw.
 */
async function expectContained(page: Page, tag: string, text: string) {
  const found = await page.locator(tag).evaluate((element, wanted) => ({
    openShadowRoot: element.shadowRoot?.mode === 'open',
    childrenOutside: [...element.childNodes].map((node) => node.nodeName),
    textInside: element.shadowRoot?.textContent?.includes(wanted) ?? false,
  }), text);
  expect(found, tag).toEqual({ openShadowRoot: true, childrenOutside: [], textInside: true });

  const changes = await page.evaluate(() => {
    type Entry = readonly [string, unknown, string];
    const before: Entry[] = (window as any).__before;
    const now: Entry[] = (window as any).__outside();
    const missingFrom = (list: Entry[]) => ([where, node, content]: Entry) =>
      !list.some((other) => other[0] === where && other[1] === node && other[2] === content);
    const name = ([where, node]: Entry) => `${where} ${(node as Node).nodeName ?? 'stylesheet'}`;
    return {
      added: now.filter(missingFrom(before)).map(name),
      removed: before.filter(missingFrom(now)).map(name),
    };
  });
  expect(changes, `document outside ${tag}`).toEqual({ added: [], removed: [] });
}

test.describe('composicion-frontend', () => {
  test('[FE-001] Todas las rutas comparten origen', async ({ playwright, browser, baseURL }) => {
    // WHEN se navega a `/`, `/sso`, `/admin`, `/academico` y `/biblioteca`
    const origin = new URL(baseURL!).origin;
    const student = await newUser(playwright, browser, baseURL!);
    const admin = await signIn(playwright, browser, baseURL!, ADMIN_EMAIL);
    const data: string[] = [];
    const credentialed: string[] = [];
    for (const session of [student, admin]) {
      const page = await session.page(browser);
      page.on('request', (r) => {
        if (['fetch', 'xhr'].includes(r.resourceType())) data.push(r.url());
      });
      page.on('response', (r) => {
        if (r.headers()['access-control-allow-credentials']) credentialed.push(r.url());
      });
      for (const route of ['/', '/sso/', '/admin', '/academico', '/biblioteca']) {
        await page.goto(route);
        await page.waitForLoadState('networkidle');
      }
    }
    // THEN todas las peticiones de datos van al mismo origen y ninguna respuesta permite credenciales CORS
    expect(data.length).toBeGreaterThan(0);
    expect(data.filter((url) => new URL(url).origin !== origin)).toEqual([]);
    expect(credentialed).toEqual([]);
  });

  test('[FE-002] Un rol sin permiso no descarga el módulo', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión `ACTIVA` cuyo único rol es ADMIN
    const admin = await signIn(playwright, browser, baseURL!, ADMIN_EMAIL);
    const page = await admin.page(browser);
    const modules: string[] = [];
    page.on('request', (r) => {
      const { pathname } = new URL(r.url());
      if (/^\/mf\/(academico|biblioteca)\//.test(pathname)) modules.push(pathname);
    });
    // WHEN navega a `/academico` y después a `/biblioteca`
    for (const route of ['/academico', '/biblioteca']) {
      await page.goto(route);
      // THEN el shell muestra "Sin acceso" en ambas rutas
      await expect(page.getByText('Sin acceso'), route).toBeVisible();
      await page.waitForLoadState('networkidle');
      // AND no hay peticiones a los módulos ni existe ningún elemento de ellos
      await expect(page.locator('mf-academico, mf-biblioteca'), route).toHaveCount(0);
    }
    expect(modules).toEqual([]);
  });

  test('[FE-003] Cada rol ve su menú', async ({ playwright, browser, baseURL }) => {
    // WHEN inician sesión un ESTUDIANTE, un DOCENTE y un ADMIN
    const sessions = [
      { session: await newUser(playwright, browser, baseURL!, 'ESTUDIANTE'), menu: ['Académico', 'Biblioteca'] },
      { session: await newUser(playwright, browser, baseURL!, 'DOCENTE'), menu: ['Académico', 'Biblioteca'] },
      { session: await signIn(playwright, browser, baseURL!, ADMIN_EMAIL), menu: ['Administración'] },
    ];
    for (const { session, menu } of sessions) {
      const page = await session.page(browser);
      await page.goto('/');
      // THEN cada uno ve solo las secciones de su rol
      await expect(page.getByRole('navigation', { name: 'Secciones' }).getByRole('link')).toHaveText(menu);
    }
  });

  test('[FE-004] Los cuatro MFE envían cabecera CSRF y cookie', async ({ playwright, browser, baseURL }) => {
    const student = await newUser(playwright, browser, baseURL!);
    const admin = await signIn(playwright, browser, baseURL!, ADMIN_EMAIL);
    const pending = await newPendingUser(playwright, browser, baseURL!);

    /** The first data operation of an MFE: a request that carries the session. */
    const check = async (request: Request, mfe: string) => {
      // THEN la petición lleva `X-CSRF-Token` y la cookie, y ninguna lleva `Authorization`
      const headers = await request.allHeaders();
      expect(headers['x-csrf-token'], mfe).toBeTruthy();
      expect(headers.cookie, mfe).toContain('__Host-sid=');
      expect(headers.authorization, mfe).toBeUndefined();
    };
    // WHEN cada MFE ejecuta una operación de datos
    for (const [session, route, path] of [
      [student, '/academico', '/graphql/academico'],
      [student, '/biblioteca', '/graphql/biblioteca'],
      [admin, '/admin', '/graphql/admin'],
    ] as const) {
      const page = await session.page(browser);
      const operation = page.waitForRequest((r) => new URL(r.url()).pathname === path);
      await page.goto(route);
      await check(await operation, path);
    }
    const sso = await (await browserContext(browser, pending.api, baseURL!)).newPage();
    await sso.goto('/sso/');
    const accept = sso.waitForRequest((r) => r.url().endsWith('/bff/auth/condiciones/aceptacion'));
    await sso.getByRole('button', { name: 'Aceptar' }).click();
    await check(await accept, 'mf-sso');
  });

  test('[FE-005] Ningún MFE llama a un backend directamente', async ({ playwright, browser, baseURL }) => {
    // WHEN se registran todas las peticiones de red durante un recorrido completo
    const origin = new URL(baseURL!).origin;
    const student = await newUser(playwright, browser, baseURL!);
    const admin = await signIn(playwright, browser, baseURL!, ADMIN_EMAIL);
    const requests: Request[] = [];
    for (const [session, routes] of [
      [student, ['/sso/', '/', '/academico', '/academico/calificaciones', '/biblioteca', '/mi-cuenta']],
      [admin, ['/', '/admin']],
    ] as const) {
      const context = await browserContext(browser, session.api, baseURL!);
      context.on('request', (r) => {
        if (!r.url().startsWith('data:') && !r.url().startsWith('blob:')) requests.push(r);
      });
      const page = await context.newPage();
      for (const route of routes) {
        await page.goto(route);
        await page.waitForLoadState('networkidle');
      }
      await context.close();
    }
    // THEN solo hay peticiones a activos estáticos, `/bff/*` y `/graphql/*`
    const ASSET = /\.(js|css|png|svg|ico|woff2?|wasm|tflite)$|^\/mf\/[a-z]+\/manifest\.json$|^\/admin\/_next\//;
    const unexpected = requests
      .filter((r) => {
        const url = new URL(r.url());
        if (url.origin !== origin) return true;
        if (/^\/(bff|graphql)\//.test(url.pathname)) return false;
        // Documents and static assets are only read.
        return r.method() !== 'GET' || !(r.resourceType() === 'document' || ASSET.test(url.pathname));
      })
      .map((r) => `${r.method()} ${r.url()}`);
    expect(requests.some((r) => r.url().includes('/graphql/'))).toBe(true);
    expect(unexpected).toEqual([]);
  });

  test('[FE-006] Política de permisos de cámara', async ({ request }) => {
    for (const route of ['/', '/sso/', '/admin', '/academico', '/biblioteca']) {
      const response = await request.get(route);
      expect(response.headers()['content-type'], route).toContain('text/html');
      expect(response.headers()['permissions-policy'], route).toContain('camera=(self)');
    }
  });

  test('[FE-007] MediaPipe se sirve localmente con integridad', async ({ playwright, browser, baseURL }) => {
    const origin = new URL(baseURL!).origin;
    const pending = await newPendingUser(playwright, browser, baseURL!);
    const context = await browserContext(browser, pending.api, baseURL!);
    await fakeCamera(context, pending.email);
    const requests: string[] = [];
    context.on('request', (r) => requests.push(r.url()));
    const page = await context.newPage();
    const served = (name: string) => page.waitForResponse((r) => r.url().endsWith(name));
    const wasm = served('/vision_wasm_internal.wasm');
    const model = served('/blaze_face_short_range.tflite');

    // WHEN `mf-sso` carga MediaPipe
    await page.goto('/sso/');
    // The camera, and with it MediaPipe, only starts after accepting the conditions on screen.
    await page.getByRole('button', { name: 'Aceptar' }).click();
    // THEN el WASM y los modelos se sirven desde el mismo origen con versión fijada
    for (const response of [await wasm, await model]) {
      const url = new URL(response.url());
      expect(url.origin).toBe(origin);
      expect(url.pathname).toMatch(/^\/sso\/mediapipe\/\d+\.\d+\.\d+[\w.-]*\//);
      expect(response.status()).toBe(200);
    }
    await expect(page.locator('script[src*="/mediapipe/"]')).toHaveAttribute('integrity', /^sha384-/);
    // The guide runs: the flat canvas has no face, so it says so.
    await expect(page.getByText('No se ve su rostro.')).toBeVisible();
    // AND sin peticiones a CDN
    expect(requests.filter((u) => u.startsWith('http') && new URL(u).origin !== origin)).toEqual([]);
    await context.close();
  });

  test('[FE-009] El shell carga el módulo desde su manifiesto con integrity', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión `ACTIVA` con rol ESTUDIANTE
    const student = await newUser(playwright, browser, baseURL!);
    const page = await student.page(browser);
    const manifest = page.waitForResponse((r) => r.url().endsWith('/mf/academico/manifest.json'));
    const entry = page.waitForResponse((r) => /\/mf\/academico\/[^/]+\.js$/.test(r.url()));

    // WHEN abre `/academico`
    await page.goto('/academico');

    // THEN el manifiesto lleva `Cache-Control: no-cache`
    expect((await manifest).headers()['cache-control']).toContain('no-cache');
    const { entry: src, integrity } = await (await manifest).json();
    // AND el `<script type="module">` usa su `entry` e `integrity`
    const script = page.locator(`script[type="module"][src="${src}"]`);
    await expect(script).toHaveAttribute('integrity', integrity);
    // AND la respuesta del `entry` es `immutable`
    expect(new URL((await entry).url()).pathname).toBe(src);
    expect((await entry).headers()['cache-control']).toContain('immutable');
    // AND hay exactamente un `mf-academico`
    await expect(page.locator('mf-academico')).toHaveCount(1);
  });

  test('[FE-012] Una ruta inexistente bajo /mf/ responde 404', async ({ request }) => {
    for (const route of [
      '/mf/academico/no-existe.js',
      '/mf/biblioteca/no-existe/manifest.json',
      '/mf/otro/manifest.json',
      '/mf/otro/x.3f2a1c9b.js',
    ]) {
      const response = await request.get(route);
      expect(response.status(), route).toBe(404);
      expect(response.headers()['content-type'] ?? '', route).not.toContain('text/html');
      expect(await response.text(), route).not.toMatch(/<!doctype html|<html/i);
    }
  });

  test('[FE-013] Una ruta profunda carga el shell y monta el módulo', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión `ACTIVA` con rol ESTUDIANTE
    const student = await newUser(playwright, browser, baseURL!);
    const page = await student.page(browser);
    const shell = await (await student.api.get('/')).text();
    // WHEN abre directamente `/biblioteca/una/ruta/profunda` en una pestaña nueva
    const document = await page.goto('/biblioteca/una/ruta/profunda');
    // THEN la respuesta del documento es el `index.html` del shell
    expect(await document!.text()).toBe(shell);
    // AND se monta un `mf-biblioteca`
    await expect(page.locator('mf-biblioteca h1')).toBeVisible();
    // The mounted module also loads its data; a title alone would pass with the service down.
    await expect(catalogue(page)).not.toHaveCount(0);
    // AND la ruta no cambia
    expect(new URL(page.url()).pathname).toBe('/biblioteca/una/ruta/profunda');
  });

  test('[FE-014] Shell y módulos comparten un solo historial', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión `ACTIVA` con rol ESTUDIANTE en `/academico`
    const student = await newUser(playwright, browser, baseURL!);
    const page = await student.page(browser);
    await page.goto('/academico');
    await expect(page.locator('mf-academico h1')).toBeVisible();
    const length = () => page.evaluate(() => history.length);
    const start = await length();

    // WHEN navega a una subruta, después a Biblioteca desde el menú del shell
    await page.getByRole('link', { name: 'Mis calificaciones' }).click();
    await expect(page).toHaveURL('/academico/calificaciones');
    // THEN cada navegación añade exactamente una entrada
    expect(await length()).toBe(start + 1);
    await page.getByRole('navigation', { name: 'Secciones' }).getByRole('link', { name: 'Biblioteca' }).click();
    await expect(page.locator('mf-biblioteca h1')).toBeVisible();
    expect(await length()).toBe(start + 2);

    // AND tras el primer "Atrás" la subruta está montada
    await page.goBack();
    await expect(page).toHaveURL('/academico/calificaciones');
    await expect(page.locator('mf-academico')).toContainText('Todavía no tienes calificaciones.');
    await expect(page.locator('mf-biblioteca')).toHaveCount(0);
    // AND tras el segundo la URL es `/academico`
    await page.goBack();
    await expect(page).toHaveURL('/academico');
  });

  test('[FE-016] Sin sesión, un módulo montado no muestra datos del usuario', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión `ACTIVA` con rol ESTUDIANTE y `mf-academico` mostrando el nombre del usuario
    const student = await newUser(playwright, browser, baseURL!);
    const page = await student.page(browser);
    const seen: string[] = [];
    page.on('console', (message) => seen.push(message.text()));
    await page.goto('/academico');
    await expect(page.locator('mf-academico')).toContainText('Usuario Sintético');
    // Subscribed after the module: it reads what the module shows before the shell leaves.
    await page.evaluate(() => {
      const shell = (window as any).__shell;
      shell.onSessionEvent((event: { type: string }) => {
        const text = document.querySelector('mf-academico')!.shadowRoot!.textContent!;
        console.log(`${event.type} ${shell.getSession() === null} ${text.includes('Usuario Sintético')}`);
      });
    });

    // WHEN el shell publica `session:ended` por un 401 del `bff`
    await student.api.post('/bff/auth/logout', { headers: { 'x-csrf-token': student.csrf }, data: {} });
    await page.getByRole('link', { name: 'Mis calificaciones' }).click();

    // THEN la pestaña termina en `/sso`
    await expect(page).toHaveURL(/\/sso\/?$/);
    // AND al avisar, `getSession()` era `null` y el módulo ya no contenía el nombre
    expect(seen).toContain('session:ended true false');
  });

  test('[FE-018] Ir a /admin y volver conserva la sesión', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión `ACTIVA` con rol ADMIN en `/`
    const admin = await signIn(playwright, browser, baseURL!, ADMIN_EMAIL);
    const context = await browserContext(browser, admin.api, baseURL!);
    const events = await authEvents(context);
    const page = await context.newPage();
    const documents: string[] = [];
    page.on('request', (r) => {
      if (r.resourceType() === 'document') documents.push(new URL(r.url()).pathname);
    });
    const sid = async () => (await context.cookies()).find((c) => c.name === '__Host-sid')!.value;
    await page.goto('/');
    const before = await sid();
    const menu = page.getByRole('navigation', { name: 'Secciones' }).getByRole('link');

    // WHEN pulsa "Administración" y después vuelve a `/`
    await menu.filter({ hasText: 'Administración' }).click();
    // THEN `/admin` lo sirve `mf-admin` sin pedir credenciales
    await expect(page.getByRole('table', { name: 'Usuarios' })).toBeVisible();
    await page.goto('/');
    // AND el shell muestra el menú del ADMIN sin pasar por `/sso`
    await expect(menu).toHaveText(['Administración']);
    expect(documents).toEqual(['/', '/admin', '/']);
    // AND la cookie es la misma y no se publica `session:ended`
    expect(await sid()).toBe(before);
    expect(events).not.toContain('session:ended');
    await context.close();
  });

  test('[FE-019] Un estudiante en /admin recibe sin acceso del servidor de mf-admin', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión `ACTIVA` con rol ESTUDIANTE
    const student = await newUser(playwright, browser, baseURL!);
    const page = await student.page(browser);
    const accepted: string[] = [];
    page.on('response', (r) => {
      if (r.url().endsWith('/graphql/admin') && r.status() === 200) accepted.push(r.url());
    });
    // WHEN navega a `/admin`
    const document = await page.goto('/admin');
    // THEN el documento del servidor dice "Sin acceso" y no contiene datos de usuarios
    const html = await document!.text();
    expect(html).toContain('Sin acceso');
    expect(html).not.toContain('@universidad.test');
    await page.waitForLoadState('networkidle');
    // AND no hay ninguna respuesta 200 de `/graphql/admin`
    expect(accepted).toEqual([]);
    // AND al volver a `/`, la sesión sigue
    await page.goto('/');
    expect((await page.request.get('/bff/session')).status()).toBe(200);
  });

  test('[FE-020] Tras el login en /sso, el shell muestra el menú sin pedir credenciales otra vez', async ({ playwright, browser, baseURL }) => {
    // Two logins with a real capture (about 6 s each) do not fit comfortably in the default 30 s.
    test.slow();
    // GIVEN un ESTUDIANTE, enrolado por la interfaz: the face login must see the same camera
    const account = await newAccount(playwright, browser, baseURL!);
    const context = await browser.newContext({ baseURL, ignoreHTTPSErrors: true });
    await fakeCamera(context, account.email);
    const page = await context.newPage();
    await firstLoginByUi(page, account);
    await page.getByRole('button', { name: 'Cerrar sesión' }).click();
    await expect(page).toHaveURL(/\/sso\/?$/);
    const events = await authEvents(context);
    const documents: string[] = [];
    page.on('request', (r) => {
      if (r.resourceType() === 'document') documents.push(new URL(r.url()).pathname);
    });

    // WHEN completa contraseña y segundo factor en `/sso` y `mf-sso` lo lleva a `/`
    await submitPassword(page, account.email, account.password);
    await captureFace(page);

    // THEN la llegada a `/` es una navegación de documento
    expect(documents).toContain('/');
    // AND el shell muestra el menú sin pedir credenciales y publica `session:started`
    await expect(page.getByRole('navigation', { name: 'Secciones' }).getByRole('link'))
      .toHaveText(['Académico', 'Biblioteca']);
    await expect(page.getByLabel('Contraseña', { exact: true })).toHaveCount(0);
    await expect.poll(() => events).toContain('session:started');
    await context.close();
  });

  test('[FE-022] Ningún nodo de un módulo queda fuera de su shadowRoot', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión `ACTIVA` con rol ESTUDIANTE y el shell cargado en `/`
    const student = await newUser(playwright, browser, baseURL!);
    const page = await student.page(browser);
    await page.goto('/');
    const menu = page.getByRole('navigation', { name: 'Secciones' }).getByRole('link');
    await expect(menu).toHaveText(['Académico', 'Biblioteca']);
    await page.waitForLoadState('networkidle');
    await rememberOutside(page);

    try {
      // WHEN abre `/academico` y «Mis calificaciones»; in-app navigation keeps one document
      await menu.filter({ hasText: 'Académico' }).click();
      const academic = page.locator('mf-academico');
      await expect(academic).toContainText('No tienes un semestre asignado.');
      await expectContained(page, 'mf-academico', 'No tienes un semestre asignado.');
      await academic.getByRole('link', { name: 'Mis calificaciones' }).click();
      await expect(academic).toContainText('Todavía no tienes calificaciones.');
      await expectContained(page, 'mf-academico', 'Todavía no tienes calificaciones.');

      // AND en `/biblioteca` busca, reserva y cancela un libro
      await menu.filter({ hasText: 'Biblioteca' }).click();
      const library = page.locator('mf-biblioteca');
      await expect(catalogue(page)).not.toHaveCount(0);
      await library.getByRole('searchbox', { name: 'Título o autor' }).fill('soledad');
      await library.getByRole('button', { name: 'Buscar' }).click();
      await expect(catalogue(page)).toHaveCount(1);
      await expectContained(page, 'mf-biblioteca', 'Cien años de soledad');
      await library.getByRole('button', { name: 'Reservar Cien años de soledad' }).click();
      const cancel = library.getByRole('button', { name: 'Cancelar la reserva de Cien años de soledad' });
      await expect(cancel).toBeVisible();
      await expectContained(page, 'mf-biblioteca', 'ACTIVA');
      await cancel.click();
      await expect(library.getByRole('region', { name: 'Mis reservas' })).toContainText('CANCELADA');
      await expectContained(page, 'mf-biblioteca', 'CANCELADA');
    } finally {
      const { data } = await student.graphql('biblioteca', '{ misReservas(estado: ACTIVA, limite: 50) { id } }');
      for (const { id } of data.misReservas) {
        await student.graphql('biblioteca', 'mutation ($id: ID!) { cancelarReserva(id: $id) { id } }', { id });
      }
    }
  });

  test('[FE-023] La composición no produce violaciones de la CSP', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión `ACTIVA` con rol ESTUDIANTE
    const student = await newUser(playwright, browser, baseURL!);
    const context = await browserContext(browser, student.api, baseURL!);
    const violations: string[] = [];
    await context.exposeFunction('reportViolation', (text: string) => violations.push(text));
    await context.addInitScript(() => {
      document.addEventListener('securitypolicyviolation', (e) =>
        (window as any).reportViolation(`${e.violatedDirective} ${e.blockedURI}`));
    });
    const page = await context.newPage();
    // WHEN recorre las rutas y subrutas; in-app navigation keeps one document
    const shell = await page.goto('/');
    await page.getByRole('link', { name: 'Académico' }).click();
    await page.getByRole('link', { name: 'Mis calificaciones' }).click();
    await expect(page).toHaveURL('/academico/calificaciones');
    await page.getByRole('link', { name: 'Biblioteca' }).click();
    await expect(catalogue(page)).not.toHaveCount(0);
    await page.goto('/biblioteca/una/subruta');
    await expect(catalogue(page)).not.toHaveCount(0);
    await page.waitForLoadState('networkidle');
    // THEN no se dispara ningún `securitypolicyviolation`
    expect(violations).toEqual([]);
    // AND la cabecera CSP cumple
    const csp = Object.fromEntries(
      shell!.headers()['content-security-policy'].split(';').map((part) => {
        const [name, ...values] = part.trim().split(/\s+/);
        return [name, values];
      }),
    );
    const scripts = csp['script-src'] ?? csp['default-src'];
    expect(scripts).not.toContain("'unsafe-inline'");
    expect(scripts).not.toContain("'unsafe-eval'");
    expect(csp['style-src'].sort()).toEqual(["'self'", "'unsafe-inline'"]);
    expect(csp['img-src'].sort()).toEqual(["'self'", 'blob:', 'data:']);
    await context.close();
  });

});
