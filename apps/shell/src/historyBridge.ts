// One history for the shell and the modules (ADR-0015, FE-014): every pushState/replaceState
// emits a popstate, so each router reads the same URL without knowing about the others.
const installed = new WeakSet<History>();

export function installHistoryBridge(target: Window): void {
  const { history } = target;
  if (installed.has(history)) return;
  installed.add(history);

  let dispatching = false;
  for (const method of ['pushState', 'replaceState'] as const) {
    const original = history[method].bind(history);
    history[method] = (data: unknown, unused: string, url?: string | URL | null) => {
      original(data, unused, url);
      // A navigation made while handling our popstate must not emit another one.
      if (dispatching) return;
      dispatching = true;
      try {
        target.dispatchEvent(new PopStateEvent('popstate', { state: data }));
      } finally {
        dispatching = false;
      }
    };
  }
}
