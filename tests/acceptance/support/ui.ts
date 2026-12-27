import type { BrowserContext, Page } from '@playwright/test';
import { expect } from './fixtures';
import { colourOf, type newAccount } from './session';
import { totpCode } from './totp';

type Account = Awaited<ReturnType<typeof newAccount>>;

/** Replaces the camera with a flat canvas of the account's colour: never a face (R8). */
export async function fakeCamera(context: BrowserContext, account: string) {
  await context.addInitScript((fill) => {
    navigator.mediaDevices.getUserMedia = async () => {
      const canvas = Object.assign(document.createElement('canvas'), { width: 640, height: 480 });
      const context = canvas.getContext('2d')!;
      const paint = () => {
        context.fillStyle = fill;
        context.fillRect(0, 0, canvas.width, canvas.height);
      };
      paint();
      // The stream only emits a frame when the canvas is painted.
      setInterval(paint, 100);
      return canvas.captureStream(30);
    };
  }, colourOf(account));
}

/** Messages of BroadcastChannel('auth'), heard by another tab so no navigation loses them. */
export async function authEvents(context: BrowserContext) {
  const events: string[] = [];
  const listener = await context.newPage();
  await listener.exposeFunction('reportAuth', (type: string) => events.push(type));
  await listener.goto('/sso/');
  await listener.evaluate(() => {
    new BroadcastChannel('auth').onmessage = (event) =>
      (window as unknown as { reportAuth: (type: string) => void }).reportAuth(event.data.type);
  });
  return events;
}

/** The capture takes 1.5 s plus 15 frames 300 ms apart. */
const AFTER_CAPTURE = { timeout: 20_000 };

export async function submitPassword(page: Page, email: string, password: string) {
  await page.getByLabel('Correo institucional').fill(email);
  await page.getByLabel('Contraseña', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Continuar' }).click();
}

export async function captureFace(page: Page) {
  await page.getByRole('button', { name: 'Comenzar' }).click();
  // Exactly the root: `/sso/` also ends with a slash.
  await expect(page).toHaveURL('/', AFTER_CAPTURE);
}

/** The whole first login through `mf-sso`, from the temporary password to an ACTIVA session. */
export async function firstLoginByUi(page: Page, account: Account) {
  await page.goto('/sso/');
  await submitPassword(page, account.email, account.temporaryPassword);

  await page.getByLabel('Contraseña actual').fill(account.temporaryPassword);
  await page.getByLabel('Contraseña nueva', { exact: true }).fill(account.password);
  await page.getByLabel('Repita la contraseña nueva').fill(account.password);
  await page.getByRole('button', { name: 'Cambiar contraseña' }).click();

  const secret = await page.locator('code.secret').innerText();
  await page.getByLabel('Código de 6 dígitos').fill(totpCode(`otpauth://totp/x?secret=${secret}`));
  await page.getByRole('button', { name: 'Activar' }).click();

  await page.getByRole('button', { name: 'Aceptar' }).click();
  await captureFace(page);
}
