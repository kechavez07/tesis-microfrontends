import { randomBytes, randomUUID } from 'node:crypto';
import { test, expect } from '../support/fixtures';
import {
  acceptConditions,
  apiContext,
  captureForm,
  csrfHeaders,
  enrol,
  faceLogin,
  newPendingUser,
  newUser,
  sessionOf,
} from '../support/session';
import { totpCode } from '../support/totp';

// Pruebas de aceptación de la capacidad "biometria".
// Fuente: openspec/specs/biometria/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.
// [BIO-013] lives in primer-ingreso.spec.ts (one shared first login).

test.describe('biometria', () => {
  test('[BIO-012] Enrolamiento sin autenticación se rechaza', async ({ playwright, browser, baseURL }) => {
    const user = await newPendingUser(playwright, browser, baseURL!);
    const unknown = () =>
      captureForm(randomUUID(), randomBytes(32).toString('base64url'), user.frame);

    // Without a cookie and with only a presession: 401.
    const anonymous = await apiContext(playwright, baseURL!);
    expect((await anonymous.post('/bff/auth/face/enroll', { multipart: unknown() })).status()).toBe(401);
    const login = await anonymous.post('/bff/auth/password', {
      data: { email: user.email, password: user.password },
    });
    expect(login.status()).toBe(200);
    expect((await anonymous.post('/bff/auth/face/enroll', { multipart: unknown() })).status()).toBe(401);

    // PENDIENTE_ENROLAMIENTO with `pwd` + `otp`, consent and a challenge: it reaches bio-svc.
    const challengeFor = async () => {
      const response = await user.api.post('/bff/auth/face/enroll/challenge', {
        headers: await csrfHeaders(user.api),
        data: {},
      });
      expect(response.status()).toBe(201);
      return (await response.json()) as { challenge_id: string; nonce: string };
    };
    const send = async (challenge: { challenge_id: string; nonce: string }) =>
      user.api.post('/bff/auth/face/enroll', {
        headers: await csrfHeaders(user.api),
        multipart: captureForm(challenge.challenge_id, challenge.nonce, user.frame),
      });
    await acceptConditions(user.api);
    const first = await challengeFor();
    const enrolled = await send(first);
    expect(enrolled.status()).toBe(201);
    expect(await enrolled.json()).toEqual({ resultado: 'ENROLADO' });
    // Only bio-svc keeps nonces: `reto_invalido` on the replay proves the first one reached it.
    // The enrolment regenerated the CSRF secret, so `send` reads it again.
    const replay = await send(first);
    expect(replay.status()).toBe(409);
    expect(await replay.json()).toEqual({ error: 'reto_invalido' });

    // The same holds for an ACTIVA session with `pwd` + `otp`.
    expect((await sessionOf(user.api)).estado).toBe('ACTIVA');
    expect((await send(await challengeFor())).status()).toBe(201);

    // An ACTIVA session whose `amr` is `pwd` + `face`: 403.
    const byFace = await apiContext(playwright, baseURL!);
    await faceLogin(byFace, user.email, user.password, user.frame);
    const forbidden = await byFace.post('/bff/auth/face/enroll', {
      headers: await csrfHeaders(byFace),
      multipart: unknown(),
    });
    expect(forbidden.status()).toBe(403);
    expect(await forbidden.json()).toEqual({ error: 'prohibido' });
    // "No template is created" on the rejected calls is internal: they never reach bio-svc
    // (services/auth-svc/tests/unit/test_face.py and test_consent.py, [BIO-012]).
  });

  test('[BIO-001] Reto emitido solo con sesión pendiente', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión `PENDIENTE_ROSTRO`
    const user = await newUser(playwright, browser, baseURL!);
    const request = await apiContext(playwright, baseURL!);
    const login = await request.post('/bff/auth/password', {
      data: { email: user.email, password: user.password },
    });
    expect(await login.json()).toEqual({ siguiente_factor: 'FACE' });

    // WHEN solicita `POST /bff/auth/face/challenge`
    const before = Date.now();
    const response = await request.post('/bff/auth/face/challenge', { data: {} });
    const after = Date.now();

    // THEN recibe `{challenge_id, nonce, instruccion, expira_en}` con `expira_en` ≤ 60 s
    expect(response.status()).toBe(201);
    const challenge = await response.json();
    expect(Object.keys(challenge).sort()).toEqual(['challenge_id', 'expira_en', 'instruccion', 'nonce']);
    expect(Date.parse(challenge.expira_en) - after).toBeLessThanOrEqual(60_000);
    expect(Date.parse(challenge.expira_en)).toBeGreaterThan(before);
    // "Only with a pending session": neither no session nor an ACTIVA one gets a challenge.
    const anonymous = await apiContext(playwright, baseURL!);
    for (const other of [anonymous, user.api]) {
      expect((await other.post('/bff/auth/face/challenge', { data: {} })).status()).toBe(401);
    }
    // AND en `bio-db` solo se guarda `nonce_hash`: internal, covered by
    // services/bio-svc/tests/integration/test_challenges.py (test_bio_001_only_the_nonce_hash_is_stored).
  });

  test('[BIO-004] Verificación correcta activa la sesión', async ({ playwright, browser, baseURL }) => {
    // GIVEN un usuario enrolado con una sesión pendiente y un reto vigente
    const user = await newUser(playwright, browser, baseURL!);
    const request = await apiContext(playwright, baseURL!);

    // WHEN envía `multipart/form-data` a `/bff/auth/face/verify` con fotogramas que superan los controles
    const verified = await faceLogin(request, user.email, user.password, user.frame);

    // THEN recibe `__Host-sid`, se elimina `__Host-presid`
    const cookies = verified
      .headersArray()
      .filter((h) => h.name.toLowerCase() === 'set-cookie')
      .map((h) => h.value);
    expect(cookies.find((c) => c.startsWith('__Host-sid='))).toMatch(/^__Host-sid=[^;]+;/);
    expect(cookies.find((c) => c.startsWith('__Host-presid='))).toContain('Max-Age=0');
    expect((await sessionOf(request)).estado).toBe('ACTIVA');
    // AND la sesión tiene `amr = ["pwd","face"]`: `amr` never reaches the browser. What it can see is
    // that the session lacks `otp`; the exact value is covered by
    // services/auth-svc/tests/integration/test_face_db.py.
    const enrolment = await request.post('/bff/auth/face/enroll/challenge', {
      headers: await csrfHeaders(request),
      data: {},
    });
    expect(enrolment.status()).toBe(403);
  });

  test('[BIO-008] Las imágenes no viajan por GraphQL', async ({ playwright, browser, baseURL }) => {
    const user = await newUser(playwright, browser, baseURL!);
    // A JPEG of synthetic noise, the size of a camera frame: never a face (R8).
    const page = await browser.newPage();
    const image = await page.evaluate(() => {
      const canvas = Object.assign(document.createElement('canvas'), { width: 640, height: 480 });
      const context = canvas.getContext('2d')!;
      const pixels = context.createImageData(canvas.width, canvas.height);
      for (let i = 0; i < pixels.data.length; i++) pixels.data[i] = Math.random() * 256;
      context.putImageData(pixels, 0, 0);
      return canvas.toDataURL('image/jpeg');
    });
    await page.close();
    expect(image.length).toBeGreaterThan(100_000);

    // WHEN se intenta enviar una imagen como variable de una operación en `/graphql/*`
    for (const module of ['admin', 'academico', 'biblioteca']) {
      const response = await user.api.post(`/graphql/${module}`, {
        headers: { 'x-csrf-token': user.csrf },
        data: { query: 'query ($imagen: String!) { __typename }', variables: { imagen: image } },
      });
      // THEN el `bff` la rechaza (tamaño o tipo) y no la reenvía a ningún servicio
      expect(response.status(), module).toBe(413);
      expect(await response.text(), module).not.toContain('"data"');
    }
    expect((await sessionOf(user.api)).estado).toBe('ACTIVA');
  });

  test('[BIO-018] Revocar el consentimiento elimina la plantilla y el siguiente ingreso exige registrarse', async ({ playwright, browser, baseURL }) => {
    // GIVEN un usuario con rostro registrado y una sesión `ACTIVA`
    const user = await newUser(playwright, browser, baseURL!);
    const page = await user.page(browser);
    await page.goto('/mi-cuenta');

    // WHEN revoca su consentimiento en «Mi cuenta»
    await page.getByRole('button', { name: 'Revocar consentimiento' }).click();
    await page.getByRole('button', { name: 'Confirmar revocación' }).click();

    // THEN la sesión termina (la siguiente petición recibe 401)
    await expect(page.getByRole('heading', { name: 'Consentimiento revocado' })).toBeVisible();
    expect((await user.api.get('/bff/session')).status()).toBe(401);
    // The physical deletion in `bio-db` and the audit are internal, covered by
    // services/bio-svc/tests/integration/test_templates.py (test_bio_029_a_late_delete_keeps_the_newer_template)
    // and services/auth-svc/tests/integration/test_first_access_db.py ([BIO-025]).

    // AND en el siguiente ingreso, la contraseña responde `siguiente_factor: TOTP` y, tras un TOTP
    // válido, la sesión queda en `PENDIENTE_ENROLAMIENTO` hasta que acepte y registre el rostro
    const again = await apiContext(playwright, baseURL!);
    const login = await again.post('/bff/auth/password', {
      data: { email: user.email, password: user.password },
    });
    expect(await login.json()).toEqual({ siguiente_factor: 'TOTP' });
    // The next time step: the code of this one was used to activate TOTP (AUT-008).
    const totp = await again.post('/bff/auth/totp', {
      data: { codigo: totpCode(user.otpauthUri, 1) },
    });
    expect(totp.status()).toBe(204);
    expect((await sessionOf(again)).estado).toBe('PENDIENTE_ENROLAMIENTO');
    await enrol(again, user.frame);
    expect((await sessionOf(again)).estado).toBe('ACTIVA');
  });

  // BLOCKED: the `reto_liveness` row (purpose ENROLAMIENTO, user and `sesion_ref`) is internal, and no
  // integration test of bio-svc reads it for an enrolment challenge. The browser part is written.
  test.fixme('[BIO-019] Reto de enrolamiento con sesión ACTIVA pwd + otp', async ({ playwright, browser, baseURL }) => {
    // GIVEN una sesión ACTIVA con `amr = ["pwd","otp"]`, CSRF válido y consentimiento vigente
    const user = await newUser(playwright, browser, baseURL!);
    // WHEN solicita `POST /bff/auth/face/enroll/challenge`
    const before = Date.now();
    const response = await user.api.post('/bff/auth/face/enroll/challenge', {
      headers: await csrfHeaders(user.api),
      data: {},
    });
    const after = Date.now();
    // THEN recibe 201 con `{challenge_id, nonce, instruccion, expira_en}` y `expira_en` ≤ 60 s
    expect(response.status()).toBe(201);
    const challenge = await response.json();
    expect(Object.keys(challenge).sort()).toEqual(['challenge_id', 'expira_en', 'instruccion', 'nonce']);
    expect(Date.parse(challenge.expira_en) - after).toBeLessThanOrEqual(60_000);
    expect(Date.parse(challenge.expira_en)).toBeGreaterThan(before);
    // AND en `bio-db` existe un `reto_liveness` con `proposito = ENROLAMIENTO`: see BLOCKED above.
  });
});
