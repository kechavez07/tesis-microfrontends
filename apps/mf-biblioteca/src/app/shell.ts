// Subset of contracts/shell-api.md used by this module.
// TODO(#89): replace with @tesis/shell-contract once the image and CI receive the `packages`
// build context.

/** BroadcastChannel that carries session events. Never credentials. */
export const AUTH_CHANNEL = 'auth';

export type Session = { usuarioId: string; nombre: string; roles: string[] };

export type SessionEvent =
  | { type: 'session:started'; roles: string[] }
  | { type: 'session:ended'; reason: 'logout' | 'expired' | 'revoked' };

export interface Shell {
  getCsrfToken(): string | null;
  getSession(): Session | null;
  onSessionEvent(handler: (event: SessionEvent) => void): () => void;
}

/** Read on demand: without the shell the module shows no data and makes no requests. */
export function shell(): Shell | undefined {
  return (window as Window & { __shell?: Shell }).__shell;
}
