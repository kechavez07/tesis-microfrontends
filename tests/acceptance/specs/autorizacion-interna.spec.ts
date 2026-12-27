import { test, expect } from '../support/fixtures';
import { newUser } from '../support/session';

// Pruebas de aceptación de la capacidad "autorizacion-interna".
// Fuente: openspec/specs/autorizacion-interna/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('autorizacion-interna', () => {
  test('[TOK-008] Mis reservas solo devuelve las del usuario', async ({ playwright, browser, baseURL }) => {
    // GIVEN dos estudiantes con reservas
    const created: { student: Awaited<ReturnType<typeof newUser>>; id: string }[] = [];
    const reserve = async () => {
      const student = await newUser(playwright, browser, baseURL!);
      const result = await student.graphql(
        'biblioteca',
        'mutation { reservar(codigoLibro: "BIB-0001") { id } }',
      );
      expect(result.errors).toBeUndefined();
      const reservation = { student, id: result.data.reservar.id as string };
      created.push(reservation);
      return reservation;
    };
    try {
      const a = await reserve();
      await reserve();
      // WHEN el estudiante A consulta `misReservas`
      const { data } = await a.student.graphql('biblioteca', '{ misReservas { id } }');
      // THEN solo recibe sus reservas
      expect(data.misReservas).toEqual([{ id: a.id }]);
    } finally {
      for (const { student, id } of created) {
        await student.graphql('biblioteca', 'mutation ($id: ID!) { cancelarReserva(id: $id) { id } }', { id });
      }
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
