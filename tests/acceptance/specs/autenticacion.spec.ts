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
    // WHEN llama a `POST /graphql/<módulo>` o `GET /bff/session`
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

  test.fixme('[AUT-014] El bloqueo no revela si la cuenta existe', async ({ page, request }) => {
    // GIVEN una cuenta existente E y un correo X que no corresponde a ninguna cuenta
    // WHEN se envían 6 `POST /bff/auth/password` con contraseña incorrecta para E y 6 para X, y después uno con la contraseña correcta de E
    // THEN las 13 respuestas tienen el mismo código HTTP y el mismo cuerpo
    // AND ninguna de ellas envía `Set-Cookie`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[AUT-015] Una contraseña temporal pide cambiarla', async ({ page, request }) => {
    // GIVEN un usuario ACTIVO con `debe_cambiar = true`
    // WHEN envía `POST /bff/auth/password` con su contraseña temporal
    // THEN recibe 200 con `{siguiente_factor: "CAMBIO_PASSWORD"}` y `Set-Cookie: __Host-presid` con `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=300`
    // AND no recibe `__Host-sid`, y con esa presesión `GET /bff/session` y `POST /graphql/<módulo>` responden 401
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[AUT-021] Confirmar el primer TOTP da una sesión pendiente de enrolamiento', async ({ page, request }) => {
    // GIVEN una presesión en `PENDIENTE_CONFIG_TOTP` con un secreto provisional emitido
    // WHEN envía `POST /bff/auth/totp/configuracion/confirmacion` con un código válido de ese secreto
    // THEN recibe 204 con `Set-Cookie: __Host-sid` (`HttpOnly; Secure; SameSite=Strict; Path=/`, sin `Domain`) y `__Host-presid=; Max-Age=0`, y ningún token en el cuerpo
    // AND `GET /bff/session` con la cookie nueva responde 200 con `estado: "PENDIENTE_ENROLAMIENTO"` y su `sid_hash` está en `user_sessions:{U}`
    // AND la petición con la `__Host-presid` anterior recibe 401
    expect(true).toBe(false); // reemplazar por la verificación real
  });
});
