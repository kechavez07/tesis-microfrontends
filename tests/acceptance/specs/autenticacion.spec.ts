import { test, expect } from '../support/fixtures';

// Pruebas de aceptación de la capacidad "autenticacion".
// Fuente: openspec/specs/autenticacion/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('autenticacion', () => {
  test.fixme('[AUT-001] Contraseña válida crea sesión pendiente', async ({ page, request }) => {
    // GIVEN un usuario ACTIVO con biometría enrolada
    // WHEN envía `POST /bff/auth/password` con credenciales correctas
    // THEN recibe `Set-Cookie: __Host-presid` con `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=300`
    // AND la respuesta indica `siguiente_factor: FACE`
    // AND no recibe `__Host-sid` ni ningún token en el cuerpo
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[AUT-002] La sesión pendiente no accede a datos', async ({ page, request }) => {
    // GIVEN un navegador con solo `__Host-presid`
    // WHEN llama a `POST /graphql` o `GET /bff/session`
    // THEN recibe 401
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[AUT-004] Mismo mensaje para cuenta inexistente y contraseña incorrecta', async ({ page, request }) => {
    // WHEN se intenta iniciar sesión con un correo inexistente y, por separado, con un correo válido y contraseña incorrecta
    // THEN ambas respuestas tienen el mismo código HTTP y el mismo cuerpo
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[AUT-007] TOTP válido activa la sesión', async ({ page, request }) => {
    // GIVEN una sesión pendiente `PENDIENTE_TOTP`
    // WHEN envía `POST /bff/auth/totp` con un código válido
    // THEN recibe `__Host-sid` y la sesión tiene `amr = ["pwd","otp"]`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[AUT-010] Cambio de contraseña revoca sesiones', async ({ page, request }) => {
    // GIVEN un usuario con sesiones activas en dos navegadores
    // WHEN cambia su contraseña desde uno
    // THEN la siguiente petición del otro navegador recibe 401
    expect(true).toBe(false); // reemplazar por la verificación real
  });
});
