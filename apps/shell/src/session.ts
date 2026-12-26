// Session of the shell (contracts/shell-api.md). Profile and CSRF token live in memory only (R1);
// BroadcastChannel('auth') carries events, never credentials (D4).
import { CANAL_AUTH, type Sesion, type SessionEvent, type ShellApi } from '@tesis/shell-contract';

export class SessionEndedError extends Error {}

export type StartResult = 'active' | 'redirected' | 'failed';

export interface SessionStore extends ShellApi {
  /** GET /bff/session; publishes session:started or redirects to /sso. */
  start(): Promise<StartResult>;
  /**
   * Revokes the biometric consent ("Mi cuenta"). Ends the session with reason "revoked" but leaves
   * this tab where it is, so the caller can tell the user what happens on the next sign-in.
   */
  revokeConsent(): Promise<void>;
  /** Closes the BroadcastChannel. */
  dispose(): void;
}

export interface SessionDeps {
  fetch: typeof fetch;
  navigate: (url: string) => void;
}

type EndReason = Extract<SessionEvent, { type: 'session:ended' }>['reason'];

const END_REASONS: readonly unknown[] = ['logout', 'expired', 'revoked'] satisfies EndReason[];
const ROLES: readonly unknown[] = ['ESTUDIANTE', 'DOCENTE', 'ADMIN'] satisfies Sesion['roles'];

/** Rebuilds a channel message as a contract event, dropping anything else; null if invalid. */
function parseEvent(data: unknown): SessionEvent | null {
  if (typeof data !== 'object' || data === null) return null;
  const { type, reason, roles } = data as Record<string, unknown>;
  if (type === 'session:ended' && END_REASONS.includes(reason)) {
    return { type, reason: reason as EndReason };
  }
  if (
    type === 'session:started' &&
    Array.isArray(roles) &&
    roles.every((role) => ROLES.includes(role))
  ) {
    return { type, roles: roles as Sesion['roles'] };
  }
  return null;
}

/** Body of GET /bff/session (contracts/openapi/bff-auth.yaml), as far as the shell reads it. */
interface SessionBody {
  perfil: { usuarioId: string; nombre: string };
  roles: Sesion['roles'];
  csrfToken: string;
  estado: string;
}

export function createSessionStore({ fetch, navigate }: SessionDeps): SessionStore {
  let session: Sesion | null = null;
  let csrfToken: string | null = null;
  let starting: Promise<StartResult> | null = null;
  // Grows on every session end, so a start in flight cannot revive an ended session.
  let ended = 0;
  const handlers = new Set<(event: SessionEvent) => void>();
  const channel = new BroadcastChannel(CANAL_AUTH);

  function emit(event: SessionEvent) {
    for (const handler of handlers) {
      try {
        handler(event);
      } catch {
        // A module bug must not stop the others. Nothing sensitive is logged (R11).
        console.error('session event handler failed');
      }
    }
  }

  function end(reason: EndReason, publish: boolean, leave = true) {
    ended += 1;
    const hadSession = session !== null;
    session = null;
    csrfToken = null;
    const event: SessionEvent = { type: 'session:ended', reason };
    emit(event);
    if (!hadSession) return;
    if (publish) channel.postMessage(event);
    if (leave) navigate('/sso');
  }

  channel.onmessage = ({ data }: MessageEvent<unknown>) => {
    const event = parseEvent(data);
    if (event?.type === 'session:ended') end(event.reason, false);
    else if (event) emit(event);
  };

  function redirect(): StartResult {
    navigate('/sso');
    return 'redirected';
  }

  async function load(): Promise<StartResult> {
    const before = ended;
    try {
      const response = await fetch('/bff/session', { credentials: 'include' });
      if (response.status === 401) return redirect();
      if (!response.ok) return 'failed';
      const body = (await response.json()) as SessionBody;
      if (ended !== before || body.estado === 'PENDIENTE_ENROLAMIENTO') return redirect();
      if (body.estado !== 'ACTIVA' || !body.perfil || !Array.isArray(body.roles)) return 'failed';
      session = {
        usuarioId: body.perfil.usuarioId,
        nombre: body.perfil.nombre,
        roles: body.roles,
      };
      csrfToken = body.csrfToken;
      const event: SessionEvent = { type: 'session:started', roles: session.roles };
      emit(event);
      channel.postMessage(event);
      return 'active';
    } catch {
      return 'failed';
    }
  }

  async function authFetch(input: RequestInfo, init: RequestInit = {}) {
    const url = new URL(input instanceof Request ? input.url : input, location.origin);
    // The CSRF token never leaves the origin of the platform (R2).
    if (url.origin !== location.origin) throw new TypeError('authFetch is same-origin only');
    const headers = new Headers(
      init.headers ?? (input instanceof Request ? input.headers : undefined),
    );
    if (csrfToken) headers.set('X-CSRF-Token', csrfToken);
    const response = await fetch(input, { ...init, headers, credentials: 'include' });
    // 403 is a CSRF, Origin or role problem, never the end of the session.
    if (response.status === 401) {
      if (session) end('expired', true);
      throw new SessionEndedError();
    }
    return response;
  }

  // The bff rejects a state-changing request without this Content-Type, even with no body.
  const post = (url: string) =>
    authFetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' } });

  return {
    authFetch,
    getCsrfToken: () => csrfToken,
    getSession: () => session,
    onSessionEvent(handler) {
      handlers.add(handler);
      return () => {
        handlers.delete(handler);
      };
    },
    async logout() {
      let response: Response;
      try {
        response = await post('/bff/auth/logout');
      } catch (error) {
        if (error instanceof SessionEndedError) return;
        throw error;
      }
      if (!response.ok) throw new Error('logout rejected');
      end('logout', true);
    },
    async revokeConsent() {
      const response = await post('/bff/auth/consentimiento/revocacion');
      if (!response.ok) throw new Error('consent revocation rejected');
      end('revoked', true, false);
    },
    start() {
      starting ??= load().finally(() => {
        starting = null;
      });
      return starting;
    },
    dispose: () => channel.close(),
  };
}

/** Defines window.__shell so that a module cannot replace it by accident (FE-015). */
export function installShell(target: object, store: ShellApi): void {
  const api: ShellApi = Object.freeze({
    authFetch: store.authFetch,
    getCsrfToken: store.getCsrfToken,
    getSession: store.getSession,
    onSessionEvent: store.onSessionEvent,
    logout: store.logout,
  });
  Object.defineProperty(target, '__shell', {
    value: api,
    writable: false,
    configurable: false,
  });
}
