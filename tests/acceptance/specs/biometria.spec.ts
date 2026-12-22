import { test, expect } from '../support/fixtures';

// Pruebas de aceptación de la capacidad "biometria".
// Fuente: openspec/specs/biometria/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.
// [BIO-013] lives in primer-ingreso.spec.ts (one shared first login).

test.describe('biometria', () => {
  test.fixme('[BIO-001] Reto emitido solo con sesión pendiente', async ({ page, request }) => {
    // GIVEN una sesión `PENDIENTE_ROSTRO`
    // WHEN solicita `POST /bff/auth/face/challenge`
    // THEN recibe `{challenge_id, nonce, instruccion, expira_en}` con `expira_en` ≤ 60 s
    // AND en `bio-db` solo se guarda `nonce_hash`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[BIO-004] Verificación correcta activa la sesión', async ({ page, request }) => {
    // GIVEN un usuario enrolado con una sesión pendiente y un reto vigente
    // WHEN envía `multipart/form-data` a `/bff/auth/face/verify` con fotogramas que superan PAD, gesto y similitud ≥ τ
    // THEN recibe `__Host-sid`, se elimina `__Host-presid` y la sesión tiene `amr = ["pwd","face"]`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[BIO-008] Las imágenes no viajan por GraphQL', async ({ page, request }) => {
    // WHEN se intenta enviar una imagen como variable de una operación en `/graphql/*`
    // THEN el `bff` la rechaza (tamaño o tipo) y no la reenvía a ningún servicio
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  // BLOCKED (#72): auth-svc has no /face/* routes, so the AND clause (the request reaches bio-svc)
  // cannot be observed. The bff half alone would not cover the scenario.
  test.fixme('[BIO-012] Enrolamiento sin autenticación se rechaza', async ({ page, request }) => {
    // WHEN se llama a `/bff/auth/face/enroll` sin cookie, con solo `__Host-presid`, o con una sesión cuyo `amr` no incluye `pwd` y `otp`
    // THEN responde 401 (sin sesión o con presesión) o 403 (sesión con otro `amr`) y no se crea plantilla
    // AND con `amr = ["pwd","otp"]`, consentimiento vigente y un reto vigente, la petición llega a `bio-svc`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[BIO-018] Revocar el consentimiento elimina la plantilla', async ({ page, request }) => {
    // WHEN el usuario revoca su consentimiento
    // THEN la plantilla se elimina físicamente, el factor pasa a TOTP y queda auditoría
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[BIO-019] Reto de enrolamiento con sesión ACTIVA pwd + otp', async ({ page, request }) => {
    // GIVEN una sesión ACTIVA con `amr = ["pwd","otp"]`, `X-CSRF-Token` válido y consentimiento biométrico vigente
    // WHEN solicita `POST /bff/auth/face/enroll/challenge`
    // THEN recibe 201 con `{challenge_id, nonce, instruccion, expira_en}` y `expira_en` ≤ 60 s
    // AND en `bio-db` existe un `reto_liveness` con `proposito = ENROLAMIENTO`, ligado al usuario y a su `sesion_ref`, que guarda `nonce_hash` y no el nonce
    expect(true).toBe(false); // reemplazar por la verificación real
  });
});
