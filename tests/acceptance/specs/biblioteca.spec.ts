import type { Page } from '@playwright/test';
import { test, expect } from '../support/fixtures';
import { email, signIn, type Session } from '../support/session';

// Pruebas de aceptación de la capacidad "biblioteca".
// Fuente: openspec/specs/biblioteca/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.
// BLOCKED: the bff posts to `/graphql` of biblioteca-svc, which only serves `/graphql/biblioteca`
// (404, so the browser gets 502). Defect of biblioteca-svc, being fixed apart.

const TITLE = 'Cien años de soledad';

/** «ningún usuario tiene reservas al empezar cada escenario» (spec, conventions). */
async function cancelAll(user: Session) {
  const { data } = await user.graphql('biblioteca', '{ misReservas(estado: ACTIVA, limite: 50) { id } }');
  for (const { id } of data.misReservas) {
    await user.graphql('biblioteca', 'mutation ($id: ID!) { cancelarReserva(id: $id) { id } }', { id });
  }
}

const reserve = async (user: Session, code: string) => {
  const result = await user.graphql(
    'biblioteca',
    'mutation ($code: String!) { reservar(codigoLibro: $code) { id } }',
    { code },
  );
  expect(result.errors).toBeUndefined();
  return result.data.reservar.id as string;
};

const books = (page: Page) => page.getByRole('list', { name: 'Libros' }).getByRole('listitem');
const reservations = (page: Page) => page.getByRole('region', { name: 'Mis reservas' }).getByRole('listitem');

test.describe('biblioteca', () => {
  test.fixme('[BIB-001] Buscar por título o por autor sin distinguir mayúsculas', async ({ playwright, browser, baseURL }) => {
    // GIVEN un estudiante semilla en `/biblioteca`
    const student = await signIn(playwright, browser, baseURL!, email('estudiante.primero.a'));
    await cancelAll(student);
    const page = await student.page(browser);
    await page.goto('/biblioteca');

    // WHEN busca «SOLEDAD» y después «garcía márquez»
    for (const term of ['SOLEDAD', 'garcía márquez']) {
      await page.getByRole('searchbox', { name: 'Título o autor' }).fill(term);
      const search = page.waitForResponse(
        (r) => r.url().endsWith('/graphql/biblioteca') && (r.request().postData() ?? '').includes(term),
      );
      await page.getByRole('button', { name: 'Buscar' }).click();
      const { data } = await (await search).json();

      // THEN las dos búsquedas devuelven «Cien años de soledad» (`BIB-0001`) con `ejemplares = 3` y `disponibles = 3`
      expect(data.libros.elementos).toContainEqual(
        expect.objectContaining({ codigo: 'BIB-0001', ejemplares: 3, disponibles: 3 }),
      );
      await expect(books(page).filter({ hasText: TITLE })).toContainText('3 de 3 disponibles');

      // AND ninguna devuelve un libro cuyo título o autor no contenga el texto buscado
      for (const book of data.libros.elementos) {
        expect(`${book.titulo}\n${book.autor}`.toLowerCase()).toContain(term.toLowerCase());
      }
      await expect(books(page)).toHaveCount(data.libros.elementos.length);
    }
  });

  test.fixme('[BIB-003] Reservar un libro disponible', async ({ playwright, browser, baseURL }) => {
    // GIVEN un docente semilla en `/biblioteca` y el libro `BIB-0001` con `disponibles = 3`
    const teacher = await signIn(playwright, browser, baseURL!, email('docente.primero'));
    await cancelAll(teacher);
    const page = await teacher.page(browser);
    await page.goto('/biblioteca');
    const book = books(page).filter({ hasText: TITLE });
    await expect(book).toContainText('3 de 3 disponibles');

    // WHEN lo reserva
    await page.getByRole('button', { name: `Reservar ${TITLE}` }).click();

    // THEN ve la reserva en estado `ACTIVA`
    await expect(reservations(page).filter({ hasText: TITLE }).filter({ hasText: 'ACTIVA' })).toHaveCount(1);
    // AND el libro muestra `disponibles = 2`
    await expect(book).toContainText('2 de 3 disponibles');
    await cancelAll(teacher);
  });

  test.fixme('[BIB-006] Cada usuario ve solo sus reservas', async ({ playwright, browser, baseURL }) => {
    // GIVEN un estudiante y un docente semilla con una reserva `ACTIVA` cada uno
    const student = await signIn(playwright, browser, baseURL!, email('estudiante.primero.a'));
    const teacher = await signIn(playwright, browser, baseURL!, email('docente.primero'));
    await cancelAll(student);
    await cancelAll(teacher);
    const own = await reserve(student, 'BIB-0001');
    await reserve(teacher, 'BIB-0002');

    // WHEN el estudiante abre «Mis reservas»
    const page = await student.page(browser);
    await page.goto('/biblioteca');

    // THEN ve solo su reserva
    await expect(reservations(page).filter({ hasText: 'ACTIVA' })).toHaveCount(1);
    await expect(reservations(page).filter({ hasText: 'ACTIVA' })).toContainText(TITLE);
    // AND no ve la del docente
    await expect(reservations(page).filter({ hasText: 'Huasipungo' })).toHaveCount(0);
    const { data } = await student.graphql('biblioteca', '{ misReservas(estado: ACTIVA) { id } }');
    expect(data.misReservas).toEqual([{ id: own }]);
    await cancelAll(student);
    await cancelAll(teacher);
  });

  test.fixme('[BIB-007] Cancelar una reserva propia libera el ejemplar', async ({ playwright, browser, baseURL }) => {
    // GIVEN un estudiante con una reserva `ACTIVA` de `BIB-0001` y el libro con `disponibles = 2`
    const student = await signIn(playwright, browser, baseURL!, email('estudiante.primero.a'));
    await cancelAll(student);
    const id = await reserve(student, 'BIB-0001');
    const page = await student.page(browser);
    await page.goto('/biblioteca');
    const book = books(page).filter({ hasText: TITLE });
    await expect(book).toContainText('2 de 3 disponibles');

    // WHEN la cancela desde «Mis reservas»
    await page.getByRole('button', { name: `Cancelar la reserva de ${TITLE}` }).click();

    // THEN la reserva pasa a `CANCELADA` con `canceladaEn` y el libro vuelve a `disponibles = 3`
    await expect(book).toContainText('3 de 3 disponibles');
    await expect(reservations(page).filter({ hasText: 'ACTIVA' })).toHaveCount(0);
    const cancelledAt = async () => {
      const { data } = await student.graphql('biblioteca', '{ misReservas(limite: 50) { id estado canceladaEn } }');
      const reservation = data.misReservas.find((r: { id: string }) => r.id === id);
      expect(reservation.estado).toBe('CANCELADA');
      return reservation.canceladaEn as string;
    };
    const first = await cancelledAt();
    expect(first).toBeTruthy();

    // AND volver a ejecutar `cancelarReserva` sobre ella devuelve la misma reserva `CANCELADA` sin cambiar `canceladaEn`
    const again = await student.graphql(
      'biblioteca',
      'mutation ($id: ID!) { cancelarReserva(id: $id) { id estado canceladaEn } }',
      { id },
    );
    expect(again.data.cancelarReserva).toEqual({ id, estado: 'CANCELADA', canceladaEn: first });
  });
});
