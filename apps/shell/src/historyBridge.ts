// One history for the shell and the modules (ADR-0015, FE-014): every pushState/replaceState
// emits a popstate, so each router reads the same URL without knowing about the others.
const installed = new WeakSet<History>();

export function installHistoryBridge(target: Window): void {
  const { history } = target;
  if (installed.has(history)) return;
  installed.add(history);

  let dispatching = false;
  const emit = (state: unknown) => target.dispatchEvent(new PopStateEvent('popstate', { state }));
  for (const method of ['pushState', 'replaceState'] as const) {
    const original = history[method].bind(history);
    history[method] = (data: unknown, unused: string, url?: string | URL | null) => {
      original(data, unused, url);
      // A navigation made while handling our popstate does not emit a nested one.
      if (dispatching) return;
      dispatching = true;
      try {
        const announced = target.location.href;
        emit(data);
        // Listeners that ran before a redirect still hold the old route: tell them once more.
        // Only once, so a listener that always navigates cannot loop.
        if (target.location.href !== announced) emit(history.state);
      } finally {
        dispatching = false;
      }
    };
  }
}
