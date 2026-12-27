import { test, expect } from '../support/fixtures';
import { correlationIds, findLeaks, readLogs, recording, servicesWith, uncorrelated, type Seen } from '../support/logs';
import { apiContext, enrol, faceLogin, newPendingUser, newUser } from '../support/session';

// Pruebas de aceptación de la capacidad "plataforma".
// Fuente: openspec/specs/plataforma/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('plataforma', () => {
  test('[PLT-002] HTTP redirige a HTTPS con HSTS', async ({ request, baseURL }) => {
    const httpUrl = process.env.HTTP_BASE_URL ?? `http://${new URL(baseURL!).hostname}`;
    const redirect = await request.get(httpUrl, { maxRedirects: 0 });
    expect([301, 302, 307, 308]).toContain(redirect.status());
    expect(redirect.headers()['location']).toMatch(/^https:\/\//);

    const secure = await request.get('/');
    expect(secure.headers()['strict-transport-security']).toMatch(/max-age=[1-9][0-9]*/);
  });

  test('[PLT-005] Endpoints internos bloqueados en el borde', async ({ request }) => {
    const response = await request.get('/internal/jwks.json');
    expect([403, 404]).toContain(response.status());
    expect(await response.text()).not.toContain('"keys"');
  });

  test('[PLT-008] Cabeceras de seguridad presentes', async ({ request }) => {
    // The edge answers the documentation 404s itself, so they must carry the headers too.
    const notFound = ['/docs', '/openapi.json'];
    for (const route of ['/', '/sso/', '/admin', '/academico', '/biblioteca', '/bff/session', ...notFound]) {
      const response = await request.get(route);
      if (notFound.includes(route)) expect(response.status(), route).toBe(404);
      const headers = response.headers();
      expect(headers['content-security-policy'], route).toContain("frame-ancestors 'none'");
      expect(headers['x-content-type-options'], route).toBe('nosniff');
      expect(headers['referrer-policy'], route).toBeTruthy();
    }
  });

  test('[PLT-009] Introspección y Swagger deshabilitados', async ({ playwright, browser, baseURL }) => {
    const user = await newUser(playwright, browser, baseURL!);
    // WHEN se envía una consulta `__schema` a cualquier `/graphql/<módulo>`
    for (const module of ['admin', 'academico', 'biblioteca'] as const) {
      const result = await user.graphql(module, '{ __schema { types { name } } }');
      // THEN la introspección se rechaza
      expect(result.errors?.length, module).toBeGreaterThan(0);
      expect(result.data?.__schema, module).toBeUndefined();
    }
    // AND las rutas de documentación devuelven 404
    for (const route of ['/docs', '/openapi.json']) {
      expect((await user.api.get(route)).status(), route).toBe(404);
    }
  });

  test('[PLT-010] Logs sin datos sensibles', async ({ playwright, browser, baseURL }) => {
    const seen: Seen = new Map();
    const recorded = recording(playwright, seen);
    // WHEN se ejecuta un login completo con rostro: primer ingreso, enrolamiento y otro ingreso
    const user = await newPendingUser(recorded, browser, baseURL!);
    await enrol(user.api, user.frame);
    const verify = '/bff/auth/face/verify';
    const before = new Set(correlationIds(verify));
    await faceLogin(await apiContext(recorded, baseURL!), user.email, user.password, user.frame);

    // AND todos los logs de las peticiones llevan `correlation_id`, el mismo en los tres servicios
    const ours = () => correlationIds(verify).filter((id) => !before.has(id));
    await expect.poll(() => ours().length).toBe(1);
    const [id] = ours();
    await expect
      .poll(() => servicesWith(readLogs(), id))
      .toEqual(expect.arrayContaining(['bff', 'auth-svc', 'bio-svc']));
    const logs = readLogs();
    for (const service of ['bff', 'auth-svc', 'bio-svc']) {
      expect(uncorrelated(logs.get(service)!), `${service}: líneas sin correlation_id`).toBe(0);
    }

    // THEN ningún log contiene la contraseña, cookies, tokens, nonces, imágenes ni embeddings
    expect([...seen.keys()].sort(), 'valores que la prueba conserva').toEqual([
      'contraseña', 'contraseña temporal', 'cookie __Host-presid', 'cookie __Host-sid',
      'código TOTP', 'fotograma en base64', 'nonce', 'secreto TOTP', 'token CSRF',
    ]);
    expect(findLeaks(logs, seen)).toEqual([]);
  });
});
