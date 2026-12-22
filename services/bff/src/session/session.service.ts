import { createHash, randomBytes } from 'node:crypto';
import { PRESESSION_TTL_SECONDS } from './cookies';
import type {
  NextFactor,
  PresessionRecord,
  Role,
  SessionRecord,
  SessionRepository,
  SessionState,
} from './session.repository';

const IDLE_TTL_SECONDS = 15 * 60;
const ABSOLUTE_TTL_MS = 8 * 60 * 60 * 1000;
// SES-017: a session that has not enrolled a face dies 15 min after creation, activity or not.
const PENDING_ENROLMENT_TTL_MS = 15 * 60 * 1000;

export interface NewPresession {
  usuarioRef: string;
  sesionRef: string;
  siguienteFactor: NextFactor;
}

export interface Identity {
  usuarioId: string;
  nombre: string;
  roles: Role[];
  amr: string[];
  estado: SessionState;
}

export interface LiveSession {
  record: SessionRecord;
  expiraInactividadEn: Date;
  expiraAbsolutaEn: Date;
}

/** 256 random bits, used both for opaque identifiers and CSRF secrets. */
const newSecret = (): string => randomBytes(32).toString('base64url');

// The store only ever sees hashes of the identifiers (R1).
export const hashOf = (identifier: string): string =>
  createHash('sha256').update(identifier).digest('hex');

export class SessionService {
  constructor(
    private readonly repository: SessionRepository,
    private readonly now: () => number = Date.now,
  ) {}

  async createPresession(input: NewPresession): Promise<string> {
    const presid = newSecret();
    const record = { ...input, creadaEn: this.now() };
    await this.repository.savePresession(hashOf(presid), record, PRESESSION_TTL_SECONDS);
    return presid;
  }

  /** The presession behind an identifier, or null when it expired or never existed. */
  getPresession(presid: string): Promise<PresessionRecord | null> {
    return this.repository.findPresession(hashOf(presid));
  }

  /** Moves a presession to its next step without renewing it. False when it is gone. */
  advancePresession(presid: string, factor: NextFactor): Promise<boolean> {
    return this.repository.updatePresessionFactor(hashOf(presid), factor);
  }

  deletePresession(presid: string): Promise<void> {
    return this.repository.removePresession(hashOf(presid));
  }

  /** Deletes the session (logout). Idempotent: an unknown identifier is a no-op. */
  async revoke(sid: string): Promise<void> {
    const sidHash = hashOf(sid);
    const record = await this.repository.find(sidHash);
    if (record) {
      await this.repository.remove(sidHash, record.usuarioId);
    }
  }

  /** Replaces a presession with a session under a new identifier (SES-003). */
  async activate(presid: string, identity: Identity): Promise<string | null> {
    const presidHash = hashOf(presid);
    const presession = await this.repository.findPresession(presidHash);
    if (!presession || presession.usuarioRef !== identity.usuarioId) {
      return null;
    }
    const sid = newSecret();
    const creadaEn = this.now();
    const lifetime =
      identity.estado === 'PENDIENTE_ENROLAMIENTO' ? PENDING_ENROLMENT_TTL_MS : ABSOLUTE_TTL_MS;
    const record: SessionRecord = {
      usuarioId: identity.usuarioId,
      nombre: identity.nombre,
      roles: identity.roles,
      estado: identity.estado,
      amr: identity.amr,
      sesionRef: presession.sesionRef,
      csrfSecret: newSecret(),
      creadaEn,
      expiraAbsoluta: creadaEn + lifetime,
    };
    const promoted = await this.repository.promote(
      presidHash,
      hashOf(sid),
      record,
      Math.min(IDLE_TTL_SECONDS, lifetime / 1000),
    );
    return promoted ? sid : null;
  }

  /**
   * Turns a pending session into an active one under a new identifier and CSRF secret
   * (SES-018). Null when the session is gone, so a revocation is never undone.
   */
  async completeEnrolment(sid: string): Promise<string | null> {
    const pending = await this.peek(sid);
    if (pending?.estado !== 'PENDIENTE_ENROLAMIENTO') {
      return null;
    }
    const newSid = newSecret();
    const creadaEn = this.now();
    const record: SessionRecord = {
      ...pending,
      estado: 'ACTIVA',
      csrfSecret: newSecret(),
      creadaEn,
      expiraAbsoluta: creadaEn + ABSOLUTE_TTL_MS,
    };
    const rotated = await this.repository.rotate(
      hashOf(sid),
      hashOf(newSid),
      record,
      IDLE_TTL_SECONDS,
    );
    return rotated ? newSid : null;
  }

  /** Reads a live session without renewing its inactivity window. */
  async peek(sid: string): Promise<SessionRecord | null> {
    const record = await this.repository.find(hashOf(sid));
    return record && record.expiraAbsoluta > this.now() ? record : null;
  }

  /** A live session by the hash a token carries in `sid` (no inactivity renewal). */
  async findByHash(sidHash: string): Promise<SessionRecord | null> {
    const record = await this.repository.find(sidHash);
    return record && record.expiraAbsoluta > this.now() ? record : null;
  }

  /** Deletes every session of a user (admin-svc revocation, TOK-021). Idempotent. */
  revokeUser(usuarioId: string): Promise<void> {
    return this.repository.revokeUser(usuarioId);
  }

  /** Reads a live session and renews its inactivity window, capped by the absolute limit. */
  async touch(sid: string): Promise<LiveSession | null> {
    const record = await this.peek(sid);
    if (!record) {
      return null;
    }
    const now = this.now();
    const expiresAt = Math.min(now + IDLE_TTL_SECONDS * 1000, record.expiraAbsoluta);
    await this.repository.renew(hashOf(sid), Math.ceil((expiresAt - now) / 1000));
    return {
      record,
      expiraInactividadEn: new Date(expiresAt),
      expiraAbsolutaEn: new Date(record.expiraAbsoluta),
    };
  }
}
