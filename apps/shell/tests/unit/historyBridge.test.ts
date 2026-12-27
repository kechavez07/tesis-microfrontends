import { afterEach, describe, expect, it, vi } from 'vitest';
import { installHistoryBridge } from '../../src/historyBridge';

const listeners: (() => void)[] = [];

function onPopState(handler: () => void) {
  window.addEventListener('popstate', handler);
  listeners.push(() => window.removeEventListener('popstate', handler));
}

afterEach(() => listeners.splice(0).forEach((remove) => remove()));

describe('historyBridge', () => {
  it.each(['pushState', 'replaceState'] as const)(
    '[FE-014] %s emite un solo popstate aunque se instale dos veces',
    (method) => {
      installHistoryBridge(window);
      installHistoryBridge(window);
      const handler = vi.fn();
      onPopState(handler);

      window.history[method]({}, '', `/academico/${method}`);

      expect(handler).toHaveBeenCalledTimes(1);
      expect(window.location.pathname).toBe(`/academico/${method}`);
    },
  );

  it('[FE-014] tras una redirección dentro del popstate, los listeners anteriores ven la ruta final', () => {
    installHistoryBridge(window);
    const seen: string[] = [];
    onPopState(() => seen.push(window.location.pathname));
    onPopState(() => window.history.replaceState({}, '', '/academico/b'));

    window.history.pushState({}, '', '/academico/a');

    expect(seen).toEqual(['/academico/a', '/academico/b']);
  });

  it('[FE-014] un listener que siempre navega provoca un solo popstate extra (sin bucles)', () => {
    installHistoryBridge(window);
    let visits = 0;
    const handler = vi.fn(() => window.history.replaceState({}, '', `/academico/${++visits}`));
    onPopState(handler);

    window.history.pushState({}, '', '/academico/a');

    expect(handler).toHaveBeenCalledTimes(2);
    expect(window.location.pathname).toBe('/academico/2');
  });

  it('[FE-014] reescribir la misma URL dentro del popstate no emite un popstate extra', () => {
    installHistoryBridge(window);
    const handler = vi.fn(() => window.history.replaceState({}, '', '/academico/misma'));
    onPopState(handler);

    window.history.pushState({}, '', '/academico/misma');

    expect(handler).toHaveBeenCalledTimes(1);
  });
});
