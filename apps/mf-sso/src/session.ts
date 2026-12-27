// Session half of mf-sso's adapter (contracts/shell-api.md): CSRF in memory only (R1) and
// session:ended on BroadcastChannel('auth'). For session-bound calls only: a 401 on the
// password or TOTP step is a failed factor, not the end of a session.
import { CANAL_AUTH, type SessionEvent } from '@tesis/shell-contract';

type EndReason = Extract<SessionEvent, { type: 'session:ended' }>['reason'];

export class SessionEndedError extends Error {}

let csrfToken: string | null = null;

export function rememberCsrfToken(token: string) {
  csrfToken = token;
}

export function endSession(reason: EndReason) {
  csrfToken = null;
  const channel = new BroadcastChannel(CANAL_AUTH);
  channel.postMessage({ type: 'session:ended', reason } satisfies SessionEvent);
  channel.close();
}

export async function authFetch(input: RequestInfo, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  if (csrfToken) headers.set('X-CSRF-Token', csrfToken);
  const response = await fetch(input, { ...init, headers, credentials: 'include' });
  if (response.status === 401) {
    endSession('expired');
    throw new SessionEndedError();
  }
  return response;
}

/** Returns a function that cancels the subscription. */
export function onSessionEnded(handler: () => void) {
  const channel = new BroadcastChannel(CANAL_AUTH);
  channel.onmessage = (event: MessageEvent<SessionEvent>) => {
    if (event.data.type !== 'session:ended') return;
    csrfToken = null;
    handler();
  };
  return () => channel.close();
}
