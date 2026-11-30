import { test as base, expect, type APIRequestContext } from '@playwright/test';

// Utilidades compartidas por las pruebas de aceptación.
// Los usuarios de prueba se crean con datos sintéticos en el entorno de pruebas; nunca con rostros reales.
type Fixtures = {
  loginPassword: (email: string, password: string) => ReturnType<APIRequestContext['post']>;
};

export const test = base.extend<Fixtures>({
  loginPassword: async ({ request }, use) => {
    await use((email, password) =>
      request.post('/bff/auth/password', { data: { email, password } }));
  },
});

export { expect };
