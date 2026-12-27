import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import { installHistoryBridge } from './historyBridge';
import { createModuleLoader } from './loader';
import { createSessionStore, installShell } from './session';

/** The order matters: history and window.__shell exist before any module script (FE-015). */
export function bootShell(root: HTMLElement, navigate: (url: string) => void): void {
  installHistoryBridge(window);
  const request: typeof fetch = (input, init) => fetch(input, init);
  const store = createSessionStore({ fetch: request, navigate });
  installShell(window, store);
  const loader = createModuleLoader({ document, elements: customElements, fetch: request });
  createRoot(root).render(
    <StrictMode>
      <App store={store} loader={loader} />
    </StrictMode>,
  );
}
