import { defineConfig, devices } from '@playwright/test';

// Pruebas de aceptación contra el sistema completo levantado con Docker Compose.
// BASE_URL apunta al edge-proxy (único punto de entrada).
const MODULES = /(academico|biblioteca|administracion)\.spec\.ts$/;

export default defineConfig({
  testDir: './specs',
  fullyParallel: false,          // los flujos de sesión comparten estado en Redis
  workers: 1,                    // los archivos comparten cuentas semilla y el administrador
  retries: process.env.CI ? 1 : 0,
  // The HTML report stores every value typed with fill(), passwords included, and CI publishes it.
  reporter: process.env.CI
    ? 'list'
    : [['list'], ['html', { open: 'never' }], ['junit', { outputFile: 'results/junit.xml' }]],
  use: {
    baseURL: process.env.BASE_URL ?? 'https://localhost',
    ignoreHTTPSErrors: true,     // certificado local de desarrollo
    trace: 'off',                 // a trace stores request bodies, passwords included
  },
  // The module scenarios change seed passwords and ADM-006 suspends a seed for good, so they run
  // after everything else, ADM-006 last.
  projects: [
    { name: 'chromium', testIgnore: MODULES, use: { ...devices['Desktop Chrome'] } },
    {
      name: 'modulos',
      testMatch: MODULES,
      grepInvert: /\[ADM-006\]/,
      dependencies: ['chromium'],
      use: { ...devices['Desktop Chrome'] },
    },
    {
      name: 'adm-006',
      testMatch: MODULES,
      grep: /\[ADM-006\]/,
      dependencies: ['modulos'],
      use: { ...devices['Desktop Chrome'] },
    },
  ],
});
