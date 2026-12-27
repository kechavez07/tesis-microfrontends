/** `PENDIENTE_ENROLAMIENTO` only reaches the routes of `pending-enrolment.gate.ts`. */
export type SessionState = 'PENDIENTE_ENROLAMIENTO' | 'ACTIVA';
export type Role = 'ESTUDIANTE' | 'DOCENTE' | 'ADMIN' | 'BIBLIOTECARIO';
export type NextFactor = 'FACE' | 'TOTP' | 'CAMBIO_PASSWORD' | 'CONFIGURAR_TOTP';

export interface PresessionRecord {
  usuarioRef: string;
  sesionRef: string;
  siguienteFactor: NextFactor;
  /** Epoch milliseconds. */
  creadaEn: number;
}

export interface SessionRecord {
  usuarioId: string;
  nombre: string;
  roles: Role[];
  estado: SessionState;
  amr: string[];
  sesionRef: string;
  csrfSecret: string;
  /** Epoch milliseconds. */
  creadaEn: number;
  /** Epoch milliseconds. */
  expiraAbsoluta: number;
}

/** Session storage. Identifiers reach it only as SHA-256 hashes. */
export interface SessionRepository {
  savePresession(presidHash: string, record: PresessionRecord, ttlSeconds: number): Promise<void>;
  findPresession(presidHash: string): Promise<PresessionRecord | null>;
  /**
   * Atomically deletes the presession and stores the session, indexed by user.
   * Returns false, storing nothing, when the presession no longer exists.
   */
  promote(
    presidHash: string,
    sidHash: string,
    record: SessionRecord,
    ttlSeconds: number,
  ): Promise<boolean>;
  /**
   * Atomically replaces a session with one under a new identifier, in the user's index too.
   * Returns false, storing nothing, when the old session no longer exists.
   */
  rotate(
    oldSidHash: string,
    sidHash: string,
    record: SessionRecord,
    ttlSeconds: number,
  ): Promise<boolean>;
  /** Deletes the session and drops it from the user's index. Idempotent. */
  remove(sidHash: string, usuarioId: string): Promise<void>;
  /**
   * Deletes every session listed in `user_sessions:{usuarioId}` and then the index itself.
   * Idempotent; other users' sessions are untouched. Rejects when the store is unreachable.
   */
  revokeUser(usuarioId: string): Promise<void>;
  /**
   * Changes the next factor of a live presession without renewing its TTL.
   * Returns false when the presession no longer exists.
   */
  updatePresessionFactor(presidHash: string, factor: NextFactor): Promise<boolean>;
  /** Deletes a presession (its attempts are over). Idempotent. */
  removePresession(presidHash: string): Promise<void>;
  find(sidHash: string): Promise<SessionRecord | null>;
  renew(sidHash: string, ttlSeconds: number): Promise<void>;
}
