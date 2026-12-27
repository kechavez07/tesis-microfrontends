import type {
  NextFactor,
  PresessionRecord,
  SessionRecord,
  SessionRepository,
} from '../../src/session/session.repository';

interface Entry<T> {
  value: T;
  expiresAt: number;
}

/**
 * In-memory test double: expires entries by the injected clock and consumes a presession
 * once. It does not keep the `user_sessions:*` index (`revokeUser` scans); that index and real
 * atomicity are verified only against Redis (tests/integration).
 */
export class InMemorySessionRepository implements SessionRepository {
  readonly presessions = new Map<string, Entry<PresessionRecord>>();
  readonly sessions = new Map<string, Entry<SessionRecord>>();
  calls = 0;

  constructor(private readonly now: () => number) {}

  async savePresession(hash: string, record: PresessionRecord, ttl: number): Promise<void> {
    this.calls += 1;
    this.presessions.set(hash, { value: record, expiresAt: this.now() + ttl * 1000 });
  }

  async findPresession(hash: string): Promise<PresessionRecord | null> {
    this.calls += 1;
    return this.live(this.presessions, hash);
  }

  async updatePresessionFactor(hash: string, factor: NextFactor): Promise<boolean> {
    this.calls += 1;
    const entry = this.presessions.get(hash);
    if (!entry || entry.expiresAt <= this.now()) {
      return false;
    }
    entry.value = { ...entry.value, siguienteFactor: factor };
    return true;
  }

  async promote(
    presidHash: string,
    sidHash: string,
    record: SessionRecord,
    ttl: number,
  ): Promise<boolean> {
    this.calls += 1;
    if (!this.live(this.presessions, presidHash)) {
      return false;
    }
    this.presessions.delete(presidHash);
    this.sessions.set(sidHash, { value: record, expiresAt: this.now() + ttl * 1000 });
    return true;
  }

  async rotate(
    oldSidHash: string,
    sidHash: string,
    record: SessionRecord,
    ttl: number,
  ): Promise<boolean> {
    this.calls += 1;
    if (!this.live(this.sessions, oldSidHash)) {
      return false;
    }
    this.sessions.delete(oldSidHash);
    this.sessions.set(sidHash, { value: record, expiresAt: this.now() + ttl * 1000 });
    return true;
  }

  async find(hash: string): Promise<SessionRecord | null> {
    this.calls += 1;
    return this.live(this.sessions, hash);
  }

  async remove(hash: string): Promise<void> {
    this.calls += 1;
    this.sessions.delete(hash);
  }

  /** Mirrors `user_sessions:{id}`: deletes every session of the user, and only theirs. */
  async revokeUser(usuarioId: string): Promise<void> {
    this.calls += 1;
    for (const [hash, entry] of this.sessions) {
      if (entry.value.usuarioId === usuarioId) {
        this.sessions.delete(hash);
      }
    }
  }

  async removePresession(hash: string): Promise<void> {
    this.calls += 1;
    this.presessions.delete(hash);
  }

  async renew(hash: string, ttl: number): Promise<void> {
    this.calls += 1;
    const entry = this.sessions.get(hash);
    if (entry) {
      entry.expiresAt = this.now() + ttl * 1000;
    }
  }

  private live<T>(map: Map<string, Entry<T>>, hash: string): T | null {
    const entry = map.get(hash);
    return entry && entry.expiresAt > this.now() ? entry.value : null;
  }
}
