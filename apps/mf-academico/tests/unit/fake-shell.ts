// Minimal stand-in for window.__shell (contracts/shell-api.md).
import type { Sesion, SessionEvent, ShellApi } from '@tesis/shell-contract';
import { vi } from 'vitest';

export type Session = Sesion;

export function fakeShell(initial: Session | null) {
  let session = initial;
  const handlers = new Set<(event: SessionEvent) => void>();
  return {
    handlers,
    authFetch: vi.fn<ShellApi['authFetch']>(),
    logout: vi.fn<ShellApi['logout']>(async () => {}),
    getSession: () => session,
    getCsrfToken: () => 'test-csrf',
    onSessionEvent: (handler: (event: SessionEvent) => void) => {
      handlers.add(handler);
      return () => void handlers.delete(handler);
    },
    start: (next: Session) => {
      session = next;
      handlers.forEach((handler) => handler({ type: 'session:started', roles: next.roles }));
    },
    end: () => {
      session = null;
      handlers.forEach((handler) => handler({ type: 'session:ended', reason: 'expired' }));
    },
  };
}

export type FakeShell = ReturnType<typeof fakeShell>;
