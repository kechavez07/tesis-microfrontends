import { test, expect } from '../support/fixtures';
import { newUser } from '../support/session';

// Pruebas de aceptación de la capacidad "autorizacion-interna".
// Fuente: openspec/specs/autorizacion-interna/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('autorizacion-interna', () => {
  // BLOCKED: the bff posts to `/graphql` of biblioteca-svc, which only serves `/graphql/biblioteca`
  // (404, so the browser gets 502). Defect of biblioteca-svc, being fixed apart.
  test.fixme('[TOK-008] Mis préstamos solo devuelve los del usuario', async ({ playwright, browser, baseURL }) => {
    // GIVEN dos estudiantes con préstamos
    const reserve = async () => {
      const student = await newUser(playwright, browser, baseURL!);
      const result = await student.graphql(
        'biblioteca',
        'mutation { reservar(codigoLibro: "BIB-0001") { id } }',
      );
      return { student, id: result.data.reservar.id as string };
    };
    const a = await reserve();
    const b = await reserve();
    // WHEN el estudiante A consulta sus préstamos
    const { data } = await a.student.graphql('biblioteca', '{ misReservas { id } }');
    // THEN solo recibe los suyos
    expect(data.misReservas).toEqual([{ id: a.id }]);
    for (const { student, id } of [a, b]) {
      await student.graphql('biblioteca', 'mutation ($id: ID!) { cancelarReserva(id: $id) { id } }', { id });
    }
  });

  test('[TOK-010] Rol insuficiente devuelve FORBIDDEN', async ({ playwright, browser, baseURL }) => {
    const student = await newUser(playwright, browser, baseURL!);
    // WHEN un ESTUDIANTE ejecuta una operación de `admin-svc`
    const result = await student.graphql('admin', '{ usuarios { total } }');
    // THEN recibe un error GraphQL `FORBIDDEN` sin detalle interno
    expect(result.errors?.map((e) => e.extensions?.code)).toEqual(['FORBIDDEN']);
    expect(result.data?.usuarios ?? null).toBeNull();
    expect(JSON.stringify(result)).not.toMatch(/stacktrace|exception|\.(ts|js):\d+|admin-svc|select /i);
  });
});
