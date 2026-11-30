import { test, expect } from '../support/fixtures';

// Pruebas de aceptación de la capacidad "biometria".
// Fuente: openspec/specs/biometria/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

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
    // WHEN se intenta enviar una imagen como variable de una operación en `/graphql`
    // THEN el `bff` la rechaza (tamaño o tipo) y no la reenvía a ningún subgrafo
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[BIO-012] Enrolamiento sin autenticación se rechaza', async ({ page, request }) => {
    // WHEN se llama a `/bff/auth/face/enroll` sin sesión ACTIVA con `amr` que incluya `pwd` y `otp`
    // THEN responde 401 o 403 y no se crea plantilla
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[BIO-013] Sin consentimiento no hay captura', async ({ page, request }) => {
    // GIVEN un usuario que no aceptó el consentimiento vigente
    // WHEN abre el enrolamiento
    // THEN `mf-sso` no solicita la cámara y ofrece continuar con TOTP
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[BIO-018] Revocar el consentimiento elimina la plantilla', async ({ page, request }) => {
    // WHEN el usuario revoca su consentimiento
    // THEN la plantilla se elimina físicamente, el factor pasa a TOTP y queda auditoría
    expect(true).toBe(false); // reemplazar por la verificación real
  });
});
