import { randomUUID } from 'node:crypto';
import type { Page } from '@playwright/test';
import { test, expect } from '../support/fixtures';
import { ADMIN_EMAIL, email, ownPassword, signIn } from '../support/session';

// Pruebas de aceptación de la capacidad "administracion".
// Fuente: openspec/specs/administracion/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.
// BLOCKED (#91): every scenario needs an ACTIVA session; see support/session.ts.

const SEEDS = [
  ['docente.primero', 'Docente Primero', 'DOCENTE'],
  ['docente.segundo', 'Docente Segundo', 'DOCENTE'],
  ['estudiante.primero.a', 'Estudiante Primero A', 'ESTUDIANTE'],
  ['estudiante.primero.b', 'Estudiante Primero B', 'ESTUDIANTE'],
  ['estudiante.segundo.a', 'Estudiante Segundo A', 'ESTUDIANTE'],
  ['estudiante.segundo.b', 'Estudiante Segundo B', 'ESTUDIANTE'],
];

const userRows = (page: Page) => page.getByRole('table', { name: 'Usuarios' }).locator('tbody tr');

test.describe('administracion', () => {
  test.fixme('[ADM-001] El administrador lista los usuarios', async ({ playwright, browser, baseURL }) => {
    // GIVEN el administrador inicial con sesión en `/admin`
    const admin = await signIn(playwright, browser, baseURL!, ADMIN_EMAIL);
    const page = await admin.page(browser);

    // WHEN abre la lista de usuarios, que ejecuta `usuarios`
    const list = page.waitForResponse(
      (r) => r.url().endsWith('/graphql/admin') && (r.request().postData() ?? '').includes('usuarios'),
    );
    await page.goto('/admin');
    const body = await (await list).text();

    // THEN ve a los usuarios semilla con email, nombre, rol y estado, ordenados por email
    for (const [account, name, role] of SEEDS) {
      const row = userRows(page).filter({ hasText: email(account) });
      // Suspended seeds (ADM-006) keep their row, so the state is not fixed here.
      for (const value of [name, role, /ACTIVO|SUSPENDIDO|BLOQUEADO/]) await expect(row).toContainText(value);
    }
    const emails = await userRows(page).locator('td:first-child').allTextContents();
    expect(emails).toEqual([...emails].sort());

    // AND ninguna fila muestra contraseñas, hashes, secretos TOTP ni datos biométricos
    const forbidden = /password|contraseña|hash|argon2|secret|otpauth|totp|embedding|plantilla/i;
    for (const row of await userRows(page).allTextContents()) expect(row).not.toMatch(forbidden);
    expect(body).not.toMatch(forbidden);
  });

  test.fixme('[ADM-003] Crear un estudiante con semestre', async ({ playwright, browser, baseURL, request, origin }) => {
    // GIVEN el administrador inicial en `/admin`
    const admin = await signIn(playwright, browser, baseURL!, ADMIN_EMAIL);
    const page = await admin.page(browser);
    await page.goto('/admin');

    // WHEN crea un usuario con email nuevo, rol `ESTUDIANTE` y semestre «Segundo semestre»
    const account = email(`adm003.${randomUUID()}`); // sorts into the first page of the list
    const form = page.getByRole('form', { name: 'Crear usuario' });
    await form.getByLabel('Correo').fill(account);
    await form.getByLabel('Nombre completo').fill('Estudiante Sintético');
    await form.getByLabel('Rol').selectOption('ESTUDIANTE');
    await form.getByLabel('Semestre').selectOption({ label: 'Segundo semestre' });
    await form.getByRole('button', { name: 'Crear' }).click();

    // THEN la pantalla muestra una vez la contraseña temporal y el usuario aparece en la lista con estado `ACTIVO`
    const notice = page.getByRole('region', { name: 'Contraseña temporal' });
    const temporary = await notice.locator('code').innerText();
    await expect(userRows(page).filter({ hasText: account })).toContainText('ACTIVO');
    await page.reload();
    await expect(userRows(page).filter({ hasText: account })).toBeVisible();
    await expect(notice).toHaveCount(0);

    // AND `asignaciones` en `/graphql/academico` devuelve para su `usuario.id` `perfil = ESTUDIANTE` y `semestre = SEGUNDO`
    const users = await admin.graphql('admin', '{ usuarios(limite: 100) { elementos { id email } } }');
    const { id } = users.data.usuarios.elementos.find((u: { email: string }) => u.email === account);
    const assigned = await admin.graphql(
      'academico',
      'query ($ids: [ID!]!) { asignaciones(usuarioIds: $ids) { usuarioId perfil semestre } }',
      { ids: [id] },
    );
    expect(assigned.data.asignaciones).toEqual([{ usuarioId: id, perfil: 'ESTUDIANTE', semestre: 'SEGUNDO' }]);

    // AND al iniciar sesión con esa contraseña temporal recibe `siguiente_factor = "CAMBIO_PASSWORD"` ([AUT-015])
    const login = await request.post('/bff/auth/password', {
      headers: { origin },
      data: { email: account, password: temporary },
    });
    expect(await login.json()).toEqual({ siguiente_factor: 'CAMBIO_PASSWORD' });
  });

  // It suspends a seed account for good: run it after every other test that signs in as it.
  test.fixme('[ADM-006] Desactivar a un usuario corta su sesión y su acceso', async ({ playwright, browser, baseURL, request, origin }) => {
    // GIVEN `docente.primero` con sesión abierta en otro navegador y el administrador en `/admin`
    const account = email('docente.primero');
    const teacher = await signIn(playwright, browser, baseURL!, account);
    const teacherPage = await teacher.page(browser);
    await teacherPage.goto('/academico');
    await expect(teacherPage.getByRole('heading', { name: 'Académico' })).toBeVisible();
    const admin = await signIn(playwright, browser, baseURL!, ADMIN_EMAIL);
    const page = await admin.page(browser);
    await page.goto('/admin');

    // WHEN el administrador lo desactiva
    const row = userRows(page).filter({ hasText: account });
    await row.getByRole('button', { name: 'Desactivar' }).click();
    await row.getByRole('button', { name: 'Confirmar desactivación' }).click();

    // THEN la lista lo muestra `SUSPENDIDO` y la siguiente petición del docente a `/graphql/academico` responde 401 y el shell lo lleva a `/sso`
    await expect(row).toContainText('SUSPENDIDO');
    const next = await teacher.api.post('/graphql/academico', {
      headers: { 'x-csrf-token': teacher.csrf },
      data: { query: '{ miSemestre { semestre } }' },
    });
    expect(next.status()).toBe(401);
    await teacherPage.reload();
    await expect(teacherPage).toHaveURL(/\/sso/);

    // AND al volver a iniciar sesión con su contraseña recibe el mismo error genérico que con una contraseña incorrecta
    const attempt = async (password: string) => {
      const response = await request.post('/bff/auth/password', {
        headers: { origin },
        data: { email: account, password },
      });
      return { status: response.status(), body: await response.text() };
    };
    const rejected = await attempt(ownPassword(account));
    expect(rejected.status).toBe(401);
    expect(rejected).toEqual(await attempt(randomUUID()));
  });
});
