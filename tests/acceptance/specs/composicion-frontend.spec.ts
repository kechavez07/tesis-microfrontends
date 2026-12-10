import { test, expect } from '../support/fixtures';

// Pruebas de aceptación de la capacidad "composicion-frontend".
// Fuente: openspec/specs/composicion-frontend/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('composicion-frontend', () => {
  test.fixme('[FE-001] Todas las rutas comparten origen', async ({ page, request }) => {
    // WHEN se navega a `/`, `/sso`, `/admin`, `/academico` y `/biblioteca`
    // THEN todas las peticiones de datos van al mismo origen y no hay respuestas con `Access-Control-Allow-Credentials`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[FE-002] Un estudiante no carga el MFE de administración', async ({ page, request }) => {
    // GIVEN una sesión con rol ESTUDIANTE
    // WHEN navega a `/admin`
    // THEN el shell no descarga el remoto de `mf-admin` y muestra "sin acceso"
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[FE-003] Cada rol ve su menú', async ({ page, request }) => {
    // WHEN inician sesión un ESTUDIANTE, un DOCENTE, un BIBLIOTECARIO y un ADMIN
    // THEN cada uno ve solo las secciones de su rol
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[FE-004] Los cuatro MFE envían cabecera CSRF y cookie', async ({ page, request }) => {
    // WHEN cada MFE ejecuta una operación de datos
    // THEN la petición lleva `X-CSRF-Token` y la cookie, y ninguna lleva `Authorization`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[FE-005] Ningún MFE llama a un backend directamente', async ({ page, request }) => {
    // WHEN se registran todas las peticiones de red durante un recorrido completo
    // THEN solo hay peticiones a activos estáticos, `/bff/*` y `/graphql/*`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[FE-006] Política de permisos de cámara', async ({ page, request }) => {
    // THEN las respuestas HTML incluyen `Permissions-Policy: camera=(self)`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[FE-007] MediaPipe se sirve localmente con integridad', async ({ page, request }) => {
    // WHEN `mf-sso` carga MediaPipe
    // THEN el WASM y los modelos se sirven desde el mismo origen con versión fijada y sin peticiones a CDN
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[FE-008] El shell lleva a /sso una sesión pendiente de enrolamiento', async ({ page, request }) => {
    // GIVEN un navegador con una sesión en `PENDIENTE_ENROLAMIENTO`
    // WHEN abre `/`, `/academico` o `/biblioteca`
    // THEN termina en `/sso` mostrando el paso de condiciones o de registro del rostro
    // AND durante el recorrido no se pide ningún `manifest.json` ni script de `/mf/academico/` o `/mf/biblioteca/` ni ningún documento de `/admin` (ADR-0015), y no hay ninguna petición a `/graphql/*`
    // AND no se publica `session:ended` en `BroadcastChannel('auth')` y la cookie sigue siendo válida (`GET /bff/session` responde 200)
    expect(true).toBe(false); // reemplazar por la verificación real
  });
});
