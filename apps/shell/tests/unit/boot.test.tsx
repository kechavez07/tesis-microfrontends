import { waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { bootShell } from '../../src/boot';

// One test per file: window.__shell cannot be redefined within a document.
describe('arranque del shell', () => {
  it('[FE-015] window.__shell ya existe cuando se inserta el primer script de un módulo', async () => {
    window.history.replaceState({}, '', '/academico');
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo) =>
        Response.json(
          input === '/bff/session'
            ? {
                perfil: { usuarioId: '00000000-0000-4000-8000-000000000001', nombre: 'Ada' },
                roles: ['ESTUDIANTE'],
                csrfToken: 'c'.repeat(32),
                estado: 'ACTIVA',
              }
            : {
                nombre: 'academico',
                elemento: 'mf-academico',
                entry: '/mf/academico/mf-academico.3f2a1c9b.js',
                integrity: `sha384-${'A'.repeat(64)}`,
              },
        ),
      ),
    );
    const atInsertion: string[][] = [];
    const record = (node: unknown) => {
      if (node instanceof HTMLScriptElement) atInsertion.push(Object.keys(window.__shell ?? {}));
    };
    for (const method of ['append', 'appendChild'] as const) {
      const original = document.head[method] as (node: Node) => unknown;
      vi.spyOn(document.head, method).mockImplementation(((node: Node) => {
        record(node);
        return original.call(document.head, node);
      }) as never);
    }
    const root = document.body.appendChild(document.createElement('div'));

    bootShell(root, vi.fn());

    await waitFor(() => expect(atInsertion).toHaveLength(1));
    expect(atInsertion[0]?.sort()).toEqual([
      'authFetch',
      'getCsrfToken',
      'getSession',
      'logout',
      'onSessionEvent',
    ]);
    expect(Object.isFrozen(window.__shell)).toBe(true);
  });
});

declare global {
  interface Window {
    readonly __shell?: object;
  }
}
