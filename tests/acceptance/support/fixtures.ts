import { test as base, expect, type APIRequestContext } from '@playwright/test';

// Utilidades compartidas por las pruebas de aceptación.
// Los usuarios de prueba se crean con datos sintéticos en el entorno de pruebas; nunca con rostros reales.
type Fixtures = {
  origin: string;
  loginPassword: (email: string, password: string) => ReturnType<APIRequestContext['post']>;
};

export const test = base.extend<Fixtures>({
  // A browser always sends Origin on a POST, and the BFF rejects the request without it.
  origin: async ({ baseURL }, use) => {
    await use(new URL(baseURL!).origin);
  },
  loginPassword: async ({ request, origin }, use) => {
    await use((email, password) =>
      request.post('/bff/auth/password', { headers: { origin }, data: { email, password } }));
  },
});

export { expect };
