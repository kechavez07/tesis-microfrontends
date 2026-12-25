import { test, expect } from '../support/fixtures';
import { newUser } from '../support/session';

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
});
