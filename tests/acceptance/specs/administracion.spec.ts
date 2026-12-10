import { test, expect } from '../support/fixtures';

// Pruebas de aceptación de la capacidad "administracion".
// Fuente: openspec/specs/administracion/spec.md. Cada título lleva el ID del escenario.
// Flujo ATDD: quita `.fixme` cuando empieces la tarea, mira la prueba fallar (RED) y luego implementa.

test.describe('administracion', () => {
  test.fixme('[ADM-001] El administrador lista los usuarios', async ({ page, request }) => {
    // GIVEN el administrador inicial con sesión en `/admin`
    // WHEN abre la lista de usuarios, que ejecuta `usuarios`
    // THEN ve a los usuarios semilla con email, nombre, rol y estado, ordenados por email
    // AND ninguna fila muestra contraseñas, hashes, secretos TOTP ni datos biométricos
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[ADM-003] Crear un estudiante con semestre', async ({ page, request }) => {
    // GIVEN el administrador inicial en `/admin`
    // WHEN crea un usuario con email nuevo, rol `ESTUDIANTE` y semestre «Segundo semestre»
    // THEN la pantalla muestra una vez la contraseña temporal y el usuario aparece en la lista con estado `ACTIVO`
    // AND `asignaciones` en `/graphql/academico` devuelve para su `usuario.id` `perfil = ESTUDIANTE` y `semestre = SEGUNDO`
    // AND al iniciar sesión con esa contraseña temporal recibe `siguiente_factor = "CAMBIO_PASSWORD"` ([AUT-015])
    expect(true).toBe(false); // reemplazar por la verificación real
  });

  test.fixme('[ADM-006] Desactivar a un usuario corta su sesión y su acceso', async ({ page, request }) => {
    // GIVEN `docente.primero` con sesión abierta en otro navegador y el administrador en `/admin`
    // WHEN el administrador lo desactiva
    // THEN la lista lo muestra `SUSPENDIDO` y la siguiente petición del docente a `/graphql/academico` responde 401 y el shell lo lleva a `/sso`
    // AND al volver a iniciar sesión con su contraseña recibe el mismo error genérico que con una contraseña incorrecta
    expect(true).toBe(false); // reemplazar por la verificación real
  });
});
