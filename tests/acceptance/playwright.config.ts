import { defineConfig, devices } from '@playwright/test';

// Pruebas de aceptación contra el sistema completo levantado con Docker Compose.
// BASE_URL apunta al edge-proxy (único punto de entrada).
export default defineConfig({
  testDir: './specs',
  fullyParallel: false,          // los flujos de sesión comparten estado en Redis
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never' }], ['junit', { outputFile: 'results/junit.xml' }]],
  use: {
    baseURL: process.env.BASE_URL ?? 'https://localhost',
    ignoreHTTPSErrors: true,     // certificado local de desarrollo
    trace: 'off',                 // a trace stores request bodies, passwords included
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
