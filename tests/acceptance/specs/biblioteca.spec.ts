import { test, expect } from '../support/fixtures';

// Pruebas de aceptación de la capacidad "biblioteca".
// Fuente: openspec/specs/biblioteca/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('biblioteca', () => {
  test.fixme('[BIB-001] Buscar por título o por autor sin distinguir mayúsculas', async ({ page, request }) => {
    // GIVEN un estudiante semilla en `/biblioteca`
    // WHEN busca «SOLEDAD» y después «garcía márquez»
    // THEN las dos búsquedas devuelven «Cien años de soledad» (`BIB-0001`) con `ejemplares = 3` y `disponibles = 3`
    // AND ninguna devuelve un libro cuyo título o autor no contenga el texto buscado
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[BIB-003] Reservar un libro disponible', async ({ page, request }) => {
    // GIVEN un docente semilla en `/biblioteca` y el libro `BIB-0001` con `disponibles = 3`
    // WHEN lo reserva
    // THEN ve la reserva en estado `ACTIVA`
    // AND el libro muestra `disponibles = 2`
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[BIB-006] Cada usuario ve solo sus reservas', async ({ page, request }) => {
    // GIVEN un estudiante y un docente semilla con una reserva `ACTIVA` cada uno
    // WHEN el estudiante abre «Mis reservas»
    // THEN ve solo su reserva
    // AND no ve la del docente
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[BIB-007] Cancelar una reserva propia libera el ejemplar', async ({ page, request }) => {
    // GIVEN un estudiante con una reserva `ACTIVA` de `BIB-0001` y el libro con `disponibles = 2`
    // WHEN la cancela desde «Mis reservas»
    // THEN la reserva pasa a `CANCELADA` con `canceladaEn` y el libro vuelve a `disponibles = 3`
    // AND volver a ejecutar `cancelarReserva` sobre ella devuelve la misma reserva `CANCELADA` sin cambiar `canceladaEn`
    expect(true).toBe(false); // reemplazar por la verificación real
  });
});
