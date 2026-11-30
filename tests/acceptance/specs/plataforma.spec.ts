import { test, expect } from '../support/fixtures';

// Pruebas de aceptación de la capacidad "plataforma".
// Fuente: openspec/specs/plataforma/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('plataforma', () => {
  test.fixme('[PLT-002] HTTP redirige a HTTPS con HSTS', async ({ page, request }) => {
    // WHEN se accede por `http://`
    // THEN responde una redirección a `https://` y las respuestas HTTPS incluyen `Strict-Transport-Security`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[PLT-005] Endpoints internos bloqueados en el borde', async ({ page, request }) => {
    // WHEN se solicita `/internal/jwks.json` desde fuera
    // THEN el `edge-proxy` responde 404 o 403
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[PLT-008] Cabeceras de seguridad presentes', async ({ page, request }) => {
    // THEN las respuestas incluyen CSP, `X-Content-Type-Options: nosniff`, `Referrer-Policy` y `frame-ancestors 'none'`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[PLT-009] Introspección y Swagger deshabilitados', async ({ page, request }) => {
    // WHEN se envía una consulta `__schema` a `/graphql` o se pide `/docs` u `/openapi.json`
    // THEN la introspección se rechaza y las rutas de documentación devuelven 404
    expect(true).toBe(false); // reemplazar por la verificación real
  });
});
