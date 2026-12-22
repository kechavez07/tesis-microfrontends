import type { SessionEvent } from '@tesis/shell-contract';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  createSessionStore,
  installShell,
  SessionEndedError,
  type SessionStore,
} from '../../src/session';

const CSRF = 'c'.repeat(32);
const session = {
  perfil: { usuarioId: '00000000-0000-4000-8000-000000000001', nombre: 'Ada Prueba' },
  roles: ['ESTUDIANTE'],
  csrfToken: CSRF,
  estado: 'ACTIVA',
  expiraInactividadEn: '2026-12-13T18:00:00Z',
  expiraAbsolutaEn: '2026-12-14T01:00:00Z',
};

const stores: SessionStore[] = [];
const channels: BroadcastChannel[] = [];

/** Fake bff: GET /bff/session answers the session, everything else `status`. */
function setup({ sessionBody = session as unknown, sessionStatus = 200, status = 204 } = {}) {
  const fetch = vi.fn<typeof globalThis.fetch>(async (input) =>
    input === '/bff/session'
      ? Response.json(sessionBody, { status: sessionStatus })
      : new Response(null, { status }),
  );
  const navigate = vi.fn();
  const store = createSessionStore({ fetch, navigate });
  stores.push(store);
  return { store, fetch, navigate };
}

/** Another tab (or a mounted module) listening on the same channel. */
function otherTab() {
  const channel = new BroadcastChannel('auth');
  const received: SessionEvent[] = [];
  channel.onmessage = (event: MessageEvent<SessionEvent>) => received.push(event.data);
  channels.push(channel);
  return { channel, received };
}

afterEach(() => {
  stores.splice(0).forEach((store) => store.dispose());
  channels.splice(0).forEach((channel) => channel.close());
});

describe('sesión del shell', () => {
  it('[SES-010] con sesión ACTIVA guarda el perfil en memoria y publica session:started', async () => {
    const tab = otherTab();
    const { store, navigate } = setup();

    await expect(store.start()).resolves.toBe('active');

    expect(store.getSession()).toEqual({ ...session.perfil, roles: session.roles });
    expect(store.getCsrfToken()).toBe(CSRF);
    await vi.waitFor(() =>
      expect(tab.received).toEqual([{ type: 'session:started', roles: ['ESTUDIANTE'] }]),
    );
    expect(navigate).not.toHaveBeenCalled();
    expect(localStorage).toHaveLength(0);
    expect(sessionStorage).toHaveLength(0);
  });

  it.each([
    ['un 401', { sessionStatus: 401 }],
    ['PENDIENTE_ENROLAMIENTO', { sessionBody: { ...session, estado: 'PENDIENTE_ENROLAMIENTO' } }],
  ])('[FE-021] ante %s redirige a /sso sin sesión', async (_case, options) => {
    const { store, navigate } = setup(options);

    await expect(store.start()).resolves.toBe('redirected');

    expect(navigate).toHaveBeenCalledWith('/sso');
    expect(store.getSession()).toBeNull();
    expect(store.getCsrfToken()).toBeNull();
  });

  it('[FE-021] ante un 500 falla sin redirigir', async () => {
    const { store, navigate } = setup({ sessionStatus: 500 });

    await expect(store.start()).resolves.toBe('failed');
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[FE-021] ante un fallo de red falla sin redirigir', async () => {
    const { store, fetch, navigate } = setup();
    fetch.mockRejectedValueOnce(new TypeError('network'));

    await expect(store.start()).resolves.toBe('failed');
    expect(navigate).not.toHaveBeenCalled();
  });

  it('authFetch añade X-CSRF-Token y credentials:include', async () => {
    const { store, fetch } = setup();
    await store.start();

    await store.authFetch('/graphql/academico', { method: 'POST' });

    const init = fetch.mock.lastCall?.[1];
    expect(init?.credentials).toBe('include');
    expect(new Headers(init?.headers).get('X-CSRF-Token')).toBe(CSRF);
  });

  it('[SES-010] un 401 en authFetch publica session:ended, limpia antes de avisar y va a /sso', async () => {
    const tab = otherTab();
    const { store, navigate } = setup({ status: 401 });
    await store.start();
    const seen = vi.fn();
    store.onSessionEvent((event) => seen(event, store.getSession(), navigate.mock.calls.length));

    await expect(store.authFetch('/graphql/academico')).rejects.toThrow(SessionEndedError);

    expect(seen).toHaveBeenCalledWith({ type: 'session:ended', reason: 'expired' }, null, 0);
    expect(navigate).toHaveBeenCalledWith('/sso');
    await vi.waitFor(() =>
      expect(tab.received).toContainEqual({ type: 'session:ended', reason: 'expired' }),
    );
  });

  it('authFetch conserva las cabeceras de un Request', async () => {
    const { store, fetch } = setup();
    await store.start();

    await store.authFetch(
      new Request(new URL('/graphql/academico', location.origin), {
        headers: { 'Content-Type': 'application/json' },
      }),
    );

    const headers = new Headers(fetch.mock.lastCall?.[1]?.headers);
    expect(headers.get('Content-Type')).toBe('application/json');
    expect(headers.get('X-CSRF-Token')).toBe(CSRF);
  });

  it.each(['https://otro.example/x', '//otro.example/x'])(
    'authFetch no envía el token CSRF a otro origen (%s)',
    async (url) => {
      const { store, fetch } = setup();
      await store.start();
      fetch.mockClear();

      await expect(store.authFetch(url)).rejects.toThrow(TypeError);

      expect(fetch).not.toHaveBeenCalled();
    },
  );

  it('dos arranques simultáneos hacen una sola petición', async () => {
    const { store, fetch } = setup();

    await Promise.all([store.start(), store.start()]);

    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('[SES-009] un logout de otra pestaña durante el arranque no deja sesión', async () => {
    const tab = otherTab();
    const { store, fetch, navigate } = setup();
    let answer = () => {};
    fetch.mockImplementationOnce(
      () => new Promise((resolve) => (answer = () => resolve(Response.json(session)))),
    );
    const seen = vi.fn();
    store.onSessionEvent(seen);

    const started = store.start();
    tab.channel.postMessage({ type: 'session:ended', reason: 'logout' });
    await vi.waitFor(() => expect(seen).toHaveBeenCalled());
    answer();

    await expect(started).resolves.toBe('redirected');
    expect(store.getSession()).toBeNull();
    expect(navigate).toHaveBeenCalledWith('/sso');
  });

  it('[SES-010] un suscriptor que falla no impide terminar la sesión', async () => {
    const { store, navigate } = setup();
    await store.start();
    const next = vi.fn();
    store.onSessionEvent(() => {
      throw new Error('module bug');
    });
    store.onSessionEvent(next);
    vi.spyOn(console, 'error').mockImplementation(() => {});

    await store.logout();

    expect(next).toHaveBeenCalled();
    expect(navigate).toHaveBeenCalledWith('/sso');
  });

  it('un 403 no termina la sesión', async () => {
    const { store, navigate } = setup({ status: 403 });
    await store.start();

    await expect(store.authFetch('/graphql/academico')).resolves.toHaveProperty('status', 403);

    expect(store.getSession()).not.toBeNull();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[SES-009] logout llama al bff, publica session:ended a las otras pestañas y va a /sso', async () => {
    const tab = otherTab();
    const { store, fetch, navigate } = setup();
    await store.start();

    await store.logout();

    const [url, init] = fetch.mock.lastCall ?? [];
    expect(url).toBe('/bff/auth/logout');
    expect(init?.method).toBe('POST');
    expect(new Headers(init?.headers).get('X-CSRF-Token')).toBe(CSRF);
    expect(store.getSession()).toBeNull();
    expect(navigate).toHaveBeenCalledWith('/sso');
    await vi.waitFor(() =>
      expect(tab.received).toContainEqual({ type: 'session:ended', reason: 'logout' }),
    );
  });

  it('[SES-009] un logout rechazado con 403 conserva la sesión', async () => {
    const { store, navigate } = setup({ status: 403 });
    await store.start();

    await expect(store.logout()).rejects.toThrow();

    expect(store.getSession()).not.toBeNull();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[SES-009] logout declara application/json, que el bff exige sin cuerpo', async () => {
    const { store, fetch } = setup();
    await store.start();

    await store.logout();

    expect(new Headers(fetch.mock.lastCall?.[1]?.headers).get('Content-Type')).toBe(
      'application/json',
    );
  });

  it('[BIO-018] revocar el consentimiento llama al bff, publica revoked y no navega', async () => {
    const tab = otherTab();
    const { store, fetch, navigate } = setup();
    await store.start();

    await store.revokeConsent();

    const [url, init] = fetch.mock.lastCall ?? [];
    expect(url).toBe('/bff/auth/consentimiento/revocacion');
    expect(init?.method).toBe('POST');
    expect(init?.credentials).toBe('include');
    expect(new Headers(init?.headers).get('X-CSRF-Token')).toBe(CSRF);
    expect(new Headers(init?.headers).get('Content-Type')).toBe('application/json');
    expect(store.getSession()).toBeNull();
    expect(store.getCsrfToken()).toBeNull();
    // The screen shows the notice first; the user leaves for /sso from there.
    expect(navigate).not.toHaveBeenCalled();
    await vi.waitFor(() =>
      expect(tab.received).toContainEqual({ type: 'session:ended', reason: 'revoked' }),
    );
  });

  it.each([403, 503])('[BIO-018] un %s no revoca nada y conserva la sesión', async (status) => {
    const { store, navigate } = setup({ status });
    await store.start();

    await expect(store.revokeConsent()).rejects.toThrow();

    expect(store.getSession()).not.toBeNull();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('[BIO-018] un 401 al revocar es fin de sesión, no una revocación', async () => {
    const { store, navigate } = setup({ status: 401 });
    await store.start();

    await expect(store.revokeConsent()).rejects.toThrow(SessionEndedError);

    expect(navigate).toHaveBeenCalledWith('/sso');
  });

  // mf-biblioteca publishes on its own channel object, so this also covers its 401.
  it.each(['logout', 'expired', 'revoked'] as const)(
    '[SES-009] un session:ended (%s) recibido por el canal limpia el estado y va a /sso',
    async (reason) => {
      const tab = otherTab();
      const { store, navigate } = setup();
      await store.start();
      const handler = vi.fn();
      store.onSessionEvent(handler);

      tab.channel.postMessage({ type: 'session:ended', reason });

      await vi.waitFor(() => expect(navigate).toHaveBeenCalledWith('/sso'));
      expect(store.getSession()).toBeNull();
      expect(store.getCsrfToken()).toBeNull();
      expect(handler).toHaveBeenCalledExactlyOnceWith({ type: 'session:ended', reason });
    },
  );

  it('[SES-009] descarta del canal los eventos sin un reason o unos roles válidos', async () => {
    const tab = otherTab();
    const { store, navigate } = setup();
    await store.start();
    const handler = vi.fn();
    store.onSessionEvent(handler);

    for (const message of [
      null,
      'session:ended',
      { type: 'session:ended' },
      { type: 'session:ended', reason: 'hacked' },
      { type: 'session:started' },
      { type: 'session:started', roles: 'ADMIN' },
      { type: 'session:started', roles: ['ADMIN', 'ROOT'] },
    ]) {
      tab.channel.postMessage(message);
    }
    // Delivered in order: once this one arrives, the invalid ones were already handled.
    tab.channel.postMessage({ type: 'session:started', roles: ['DOCENTE'], extra: 'x' });

    await vi.waitFor(() => expect(handler).toHaveBeenCalled());
    expect(handler.mock.calls).toEqual([[{ type: 'session:started', roles: ['DOCENTE'] }]]);
    expect(store.getSession()).not.toBeNull();
    expect(navigate).not.toHaveBeenCalled();
  });

  it('onSessionEvent deja de avisar tras cancelar la suscripción', async () => {
    const { store } = setup();
    await store.start();
    const handler = vi.fn();

    store.onSessionEvent(handler)();
    await store.logout();

    expect(handler).not.toHaveBeenCalled();
  });

  it('[FE-015] expone window.__shell congelado y no sustituible', () => {
    const { store } = setup();
    const target: { __shell?: Record<string, unknown> } = {};

    installShell(target, store);
    const api = target.__shell;

    expect(Object.keys(api ?? {}).sort()).toEqual([
      'authFetch',
      'getCsrfToken',
      'getSession',
      'logout',
      'onSessionEvent',
    ]);
    expect(Object.isFrozen(api)).toBe(true);
    expect(() => {
      target.__shell = {};
    }).toThrow(TypeError);
    expect(() => {
      api!.getSession = () => null;
    }).toThrow(TypeError);
    expect(target.__shell).toBe(api);
  });
});
