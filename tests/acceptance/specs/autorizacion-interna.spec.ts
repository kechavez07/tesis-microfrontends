import { test, expect } from '../support/fixtures';

// Pruebas de aceptación de la capacidad "autorizacion-interna".
// Fuente: openspec/specs/autorizacion-interna/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('autorizacion-interna', () => {
  test.fixme('[TOK-008] Mis préstamos solo devuelve los del usuario', async ({ page, request }) => {
    // GIVEN dos estudiantes con préstamos
    // WHEN el estudiante A consulta `MisPrestamos`
    // THEN solo recibe sus préstamos
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[TOK-010] Rol insuficiente devuelve FORBIDDEN', async ({ page, request }) => {
    // WHEN un ESTUDIANTE ejecuta una operación de `admin-svc`
    // THEN recibe un error GraphQL `FORBIDDEN` sin detalle interno
    expect(true).toBe(false); // reemplazar por la verificación real
  });
});
