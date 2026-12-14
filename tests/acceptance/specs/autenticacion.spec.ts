import { test, expect } from '../support/fixtures';
import { SEED_EMAIL, seedPassword } from '../support/users';

// Pruebas de aceptación de la capacidad "autenticacion".
// Fuente: openspec/specs/autenticacion/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

const MODULES = ['admin', 'academico', 'biblioteca'];
const setCookies = (response: { headersArray(): { name: string; value: string }[] }) =>
  response.headersArray().filter((h) => h.name.toLowerCase() === 'set-cookie').map((h) => h.value);

test.describe('autenticacion', () => {
  test.fixme('[AUT-001] Contraseña válida crea sesión pendiente', async ({ page, request }) => {
    // GIVEN un usuario ACTIVO con biometría enrolada
    // WHEN envía `POST /bff/auth/password` con credenciales correctas
    // THEN recibe `Set-Cookie: __Host-presid` con `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=300`
    // AND la respuesta indica `siguiente_factor: FACE`
    // AND no recibe `__Host-sid` ni ningún token en el cuerpo
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test('[AUT-002] La sesión pendiente no accede a datos', async ({ request, origin, loginPassword }) => {
    // GIVEN un navegador con solo `__Host-presid`
    // WHEN llama a `POST /graphql/<módulo>` o `GET /bff/session`
    // THEN recibe 401
    const login = await loginPassword(SEED_EMAIL.pendingSession, seedPassword());
    expect(login.status()).toBe(200);
    const { cookies } = await request.storageState();
    expect(cookies.map((c) => c.name)).toEqual(['__Host-presid']);

    expect((await request.get('/bff/session')).status()).toBe(401);
    for (const module of MODULES) {
      const response = await request.post(`/graphql/${module}`, {
        headers: { origin },
        data: { query: '{ __typename }' },
      });
      expect(response.status(), module).toBe(401);
    }
  });

  test('[AUT-004] Mismo mensaje para cuenta inexistente y contraseña incorrecta', async ({ loginPassword }) => {
    // WHEN se intenta iniciar sesión con un correo inexistente y, por separado, con un correo válido y contraseña incorrecta
    // THEN ambas respuestas tienen el mismo código HTTP y el mismo cuerpo
    // Without this the scenario also passes on an empty database.
    expect((await loginPassword(SEED_EMAIL.wrongPassword, seedPassword())).status()).toBe(200);

    const unknown = await loginPassword('nadie.aut004@universidad.test', 'synthetic-wrong-password');
    const wrong = await loginPassword(SEED_EMAIL.wrongPassword, 'synthetic-wrong-password');

    expect(unknown.status()).toBe(401);
    expect(wrong.status()).toBe(unknown.status());
    expect(await wrong.text()).toBe(await unknown.text());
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

  test.describe('bloqueo de cuenta', () => {
    // A retry would meet the account this test has just locked.
    test.describe.configure({ retries: 0 });

    test('[AUT-014] El bloqueo no revela si la cuenta existe', async ({ loginPassword }) => {
      // GIVEN una cuenta existente E y un correo X que no corresponde a ninguna cuenta
      // WHEN se envían 6 `POST /bff/auth/password` con contraseña incorrecta para E y 6 para X, y después uno con la contraseña correcta de E
      // THEN las 13 respuestas tienen el mismo código HTTP y el mismo cuerpo
      // AND ninguna de ellas envía `Set-Cookie`
      // E must exist and be unlocked: this locks it for 15 minutes, so it needs a fresh database.
      expect((await loginPassword(SEED_EMAIL.lockout, seedPassword())).status()).toBe(200);

      const attempts: [string, string][] = [
        ...Array<[string, string]>(6).fill([SEED_EMAIL.lockout, 'synthetic-wrong-password']),
        ...Array<[string, string]>(6).fill(['nadie.aut014@universidad.test', 'synthetic-wrong-password']),
        [SEED_EMAIL.lockout, seedPassword()],
      ];
      const answers: string[] = [];
      for (const [email, password] of attempts) {
        const response = await loginPassword(email, password);
        expect(setCookies(response)).toEqual([]);
        answers.push(`${response.status()} ${await response.text()}`);
      }

      expect(answers).toHaveLength(13);
      expect(answers[0]).toMatch(/^401 /);
      expect(new Set(answers).size).toBe(1);
    });
  });

  test('[AUT-015] Una contraseña temporal pide cambiarla', async ({ request, origin, loginPassword }) => {
    // GIVEN un usuario ACTIVO con `debe_cambiar = true`
    // WHEN envía `POST /bff/auth/password` con su contraseña temporal
    // THEN recibe 200 con `{siguiente_factor: "CAMBIO_PASSWORD"}` y `Set-Cookie: __Host-presid` con `HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=300`
    // AND no recibe `__Host-sid`, y con esa presesión `GET /bff/session` y `POST /graphql/<módulo>` responden 401
    const login = await loginPassword(SEED_EMAIL.temporaryPassword, seedPassword());

    expect(login.status()).toBe(200);
    expect(await login.json()).toEqual({ siguiente_factor: 'CAMBIO_PASSWORD' });
    const cookies = setCookies(login);
    expect(cookies).toHaveLength(1);
    const [pair, ...attributes] = cookies[0].split(';').map((part) => part.trim());
    expect(pair).toMatch(/^__Host-presid=.+/);
    expect(attributes.sort()).toEqual(
      ['HttpOnly', 'Max-Age=300', 'Path=/', 'SameSite=Strict', 'Secure'],
    );

    expect((await request.get('/bff/session')).status()).toBe(401);
    for (const module of MODULES) {
      const response = await request.post(`/graphql/${module}`, {
        headers: { origin },
        data: { query: '{ __typename }' },
      });
      expect(response.status(), module).toBe(401);
    }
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
