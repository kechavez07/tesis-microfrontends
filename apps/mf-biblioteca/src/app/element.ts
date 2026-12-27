import { createCustomElement } from '@angular/elements';
import { createApplication } from '@angular/platform-browser';
import { App } from './app';
import { appConfig } from './app.config';

const TAG = 'mf-biblioteca';

/** Defines <mf-biblioteca> once; the shell waits for it with customElements.whenDefined. */
export async function registerLibraryElement(): Promise<void> {
  if (customElements.get(TAG)) return;
  const { injector } = await createApplication(appConfig);
  customElements.define(TAG, createCustomElement(App, { injector }));
}
