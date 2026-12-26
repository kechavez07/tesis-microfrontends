import { readFileSync } from 'node:fs';

// Synthetic seed users (services/auth-svc/app/seed_users.py). One per scenario that
// mutates account state, so lockouts and failure counters do not leak between tests.
export const SEED_EMAIL = {
  pendingSession: 'estudiante.primero.a@universidad.test',
  wrongPassword: 'estudiante.primero.b@universidad.test',
  lockout: 'estudiante.segundo.b@universidad.test',
  temporaryPassword: 'docente.primero@universidad.test',
  firstLogin: 'docente.segundo@universidad.test',
} as const;

/** The initial password is a Docker secret: it is read from its file, never written in the repo. */
export function seedPassword(): string {
  const file = process.env.SEMILLAS_PASSWORD_INICIAL_FILE;
  if (!file) throw new Error('SEMILLAS_PASSWORD_INICIAL_FILE is not set');
  return readFileSync(file, 'utf8').trim();
}
