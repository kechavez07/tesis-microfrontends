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

  it('[FE-014] una navegación hecha dentro del popstate no emite otro (sin bucles)', () => {
    installHistoryBridge(window);
    const handler = vi.fn(() => window.history.replaceState({}, '', '/academico/b'));
    onPopState(handler);

    window.history.pushState({}, '', '/academico/a');

    expect(handler).toHaveBeenCalledTimes(1);
    expect(window.location.pathname).toBe('/academico/b');
  });
});
