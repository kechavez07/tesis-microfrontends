import { afterEach, describe, expect, it, vi } from 'vitest';
import { authFetch, loadSession, onSessionEnded, SessionEndedError } from '../../lib/session';

const assign = vi.fn();

function stubFetch(...responses: Response[]) {
  const fetchMock = vi.fn<typeof fetch>(
    async () => responses.shift() ?? new Response(null, { status: 500 }),
  );
  vi.stubGlobal('fetch', fetchMock);
  vi.stubGlobal('location', { assign });
  return fetchMock;
}

const headersOf = (init?: RequestInit) => new Headers(init?.headers);

afterEach(() => {
  vi.unstubAllGlobals();
  assign.mockReset();
});

describe('mf-admin session adapter', () => {
  it('[ADM-001] keeps the CSRF token in memory and sends it with the cookie', async () => {
    const fetchMock = stubFetch(Response.json({ csrfToken: 'csrf-1' }), Response.json({}));

    await loadSession();
    await authFetch('/graphql/admin', { method: 'POST' });

    const [, init] = fetchMock.mock.calls[1];
    expect(headersOf(init).get('X-CSRF-Token')).toBe('csrf-1');
    expect(init?.credentials).toBe('include');
    expect(localStorage.length + sessionStorage.length).toBe(0);
  });

  it('[ADM-006] on 401 publishes session:ended and navigates to /sso', async () => {
    stubFetch(new Response(null, { status: 401 }));
    const listener = new BroadcastChannel('auth');
    const received = new Promise((resolve) => {
      listener.onmessage = (event) => resolve(event.data);
    });

    await expect(authFetch('/graphql/admin')).rejects.toBeInstanceOf(SessionEndedError);

    await expect(received).resolves.toEqual({ type: 'session:ended', reason: 'expired' });
    expect(assign).toHaveBeenCalledWith('/sso');
    listener.close();
  });

  it('does not treat a 403 as the end of the session', async () => {
    stubFetch(new Response(null, { status: 403 }));

    const response = await authFetch('/graphql/admin');

    expect(response.status).toBe(403);
    expect(assign).not.toHaveBeenCalled();
  });

  it('forgets the token and calls the handler when another tab ends the session', async () => {
    const fetchMock = stubFetch(Response.json({ csrfToken: 'csrf-1' }), Response.json({}));
    await loadSession();
    const ended = new Promise<void>((resolve) => {
      const stop = onSessionEnded(() => {
        stop();
        resolve();
      });
    });

    const other = new BroadcastChannel('auth');
    other.postMessage({ type: 'session:ended', reason: 'logout' });
    await ended;
    other.close();
    await authFetch('/graphql/admin');

    expect(headersOf(fetchMock.mock.calls[1][1]).has('X-CSRF-Token')).toBe(false);
  });
});
