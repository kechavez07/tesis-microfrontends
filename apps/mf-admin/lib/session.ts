// mf-admin's own adapter for contracts/shell-api.md (per-route exception): CSRF token in memory
// only (R1), same-origin cookie, and 401 ends the session for every tab.

const CHANNEL = 'auth';
const SSO_PATH = '/sso';

export class SessionEndedError extends Error {}

let csrfToken: string | null = null;

function publishExpired() {
  const channel = new BroadcastChannel(CHANNEL);
  channel.postMessage({ type: 'session:ended', reason: 'expired' });
  channel.close();
}

/** fetch with the session cookie and X-CSRF-Token. A 403 is not the end of a session. */
export async function authFetch(input: RequestInfo, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  if (csrfToken) headers.set('X-CSRF-Token', csrfToken);
  const response = await fetch(input, { ...init, headers, credentials: 'include' });
  if (response.status === 401) {
    csrfToken = null;
    publishExpired();
    // /sso is another app, outside this zone's basePath.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    window.location.assign(SSO_PATH);
    throw new SessionEndedError();
  }
  return response;
}

export async function loadSession() {
  const response = await authFetch('/bff/session');
  if (!response.ok) throw new Error('session unavailable');
  const body = (await response.json()) as { csrfToken: string };
  csrfToken = body.csrfToken;
}

/** Session ended from another tab. Returns a function that cancels the subscription. */
export function onSessionEnded(handler: () => void) {
  const channel = new BroadcastChannel(CHANNEL);
  channel.onmessage = (event: MessageEvent<{ type: string }>) => {
    if (event.data.type !== 'session:ended') return;
    csrfToken = null;
    handler();
  };
  return () => channel.close();
}
