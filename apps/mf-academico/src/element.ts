import { createElement, StrictMode } from 'react';
import { flushSync } from 'react-dom';
import { createRoot, type Root } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import type {} from '@tesis/shell-contract/global';
import App from './App';
import styles from './styles';

const TAG = 'mf-academico';

/** Defines <mf-academico> once; the shell waits for it with customElements.whenDefined. */
export function registerAcademicElement(): void {
  if (customElements.get(TAG)) return;

  const sheet = new CSSStyleSheet();
  sheet.replaceSync(styles);

  class AcademicElement extends HTMLElement {
    #root: Root | undefined;
    #container: HTMLDivElement | undefined;
    #unsubscribe: (() => void) | undefined;

    connectedCallback(): void {
      const shadow = this.shadowRoot ?? this.attachShadow({ mode: 'open' });
      shadow.adoptedStyleSheets = [sheet];
      const container = document.createElement('div');
      shadow.append(container);
      const root = createRoot(container);
      this.#container = container;
      this.#root = root;

      // Read on demand: without the shell the module shows no data and makes no requests.
      const shell = window.__shell;
      // The router follows the shell's historyBridge through popstate; it never wraps history.
      const render = () =>
        root.render(
          createElement(
            StrictMode,
            null,
            createElement(
              BrowserRouter,
              { basename: '/academico' },
              createElement(App, { session: shell?.getSession() ?? null }),
            ),
          ),
        );
      render();
      // Synchronous: the shell navigates to /sso right after notifying its subscribers.
      this.#unsubscribe = shell?.onSessionEvent(() => flushSync(render));
    }

    disconnectedCallback(): void {
      this.#unsubscribe?.();
      const root = this.#root;
      const container = this.#container;
      // Queued: React forbids unmounting a root while it is rendering.
      queueMicrotask(() => {
        root?.unmount();
        container?.remove();
      });
    }
  }

  customElements.define(TAG, AcademicElement);
}
