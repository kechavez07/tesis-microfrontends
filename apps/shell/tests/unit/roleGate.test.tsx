import { act, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { bootShell } from '../../src/boot';

// Boots the real shell (real loader, no doubles): window.__shell allows one boot per document.
describe('arranque del shell sin permiso sobre los módulos', () => {
  it('[FE-002] un ADMIN no pide nada de /mf/ ni crea elementos al recorrer los módulos', async () => {
    window.history.replaceState({}, '', '/academico');
    const fetch = vi.fn<typeof globalThis.fetch>(async () =>
      Response.json({
        perfil: { usuarioId: '00000000-0000-4000-8000-000000000001', nombre: 'Ada Prueba' },
        roles: ['ADMIN'],
        csrfToken: 'c'.repeat(32),
        estado: 'ACTIVA',
      }),
    );
    vi.stubGlobal('fetch', fetch);
    const root = document.body.appendChild(document.createElement('div'));
    const untouched = () => {
      expect(screen.getByText('Sin acceso')).toBeInTheDocument();
      expect(document.querySelector('script, mf-academico, mf-biblioteca')).toBeNull();
    };

    await act(async () => bootShell(root, vi.fn()));
    await screen.findByText('Sin acceso');
    untouched();
    await act(async () => window.history.pushState({}, '', '/biblioteca'));
    untouched();

    expect(fetch.mock.calls.map(([input]) => input)).toEqual(['/bff/session']);
  });
});
