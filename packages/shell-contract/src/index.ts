// Types published for the shell and the micro-frontends. The source of truth is
// contracts/shell-api.md and contracts/manifiesto.md; change those first.

/** BroadcastChannel that carries session events between tabs. Never credentials. */
export const CANAL_AUTH = 'auth';

/** Platform roles (ADR-0022). */
export type Rol = 'ESTUDIANTE' | 'DOCENTE' | 'ADMIN';

/** Profile and roles of the active session (GET /bff/session). */
export type Sesion = {
  usuarioId: string;
  nombre: string;
  roles: Rol[];
};

export type SessionEvent =
  | { type: 'session:started'; roles: Rol[] }
  | { type: 'session:ended'; reason: 'logout' | 'expired' | 'revoked' };

/** The only interface a micro-frontend may depend on, exposed as `window.__shell`. */
export interface ShellApi {
  /** fetch with credentials:'include' and X-CSRF-Token. Throws SessionEndedError on 401. */
  authFetch(input: RequestInfo, init?: RequestInit): Promise<Response>;
  /** Anti-CSRF token of the active session. Kept in memory only. Never a JWT. */
  getCsrfToken(): string | null;
  /** Always returns the current state; null when there is no active session. */
  getSession(): Sesion | null;
  /** Session events from this tab and the others. Returns an unsubscribe function. */
  onSessionEvent(handler: (e: SessionEvent) => void): () => void;
  /** POST /bff/auth/logout and publishes session:ended. */
  logout(): Promise<void>;
}

/**
 * `/mf/<nombre>/manifest.json`. The shape alone does not make a manifest valid:
 * the shell must check every rule in contracts/manifiesto.md and fail closed.
 */
export type ManifiestoModulo = {
  nombre: string;
  elemento: string;
  entry: string;
  integrity: string;
};
