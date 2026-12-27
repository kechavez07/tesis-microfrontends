import type { Redis } from 'ioredis';
import type {
  NextFactor,
  PresessionRecord,
  SessionRecord,
  SessionRepository,
} from './session.repository';

const presessionKey = (hash: string): string => `presess:${hash}`;
const sessionKey = (hash: string): string => `sess:${hash}`;
const userKey = (usuarioId: string): string => `user_sessions:${usuarioId}`;

// A script runs atomically: only the caller that deletes the presession stores a session.
const PROMOTE = `
if redis.call('DEL', KEYS[1]) == 0 then
  return 0
end
redis.call('SET', KEYS[2], ARGV[1], 'EX', ARGV[2])
redis.call('SADD', KEYS[3], ARGV[3])
-- The index outlives its longest session: a short pending one never shortens it.
if redis.call('TTL', KEYS[3]) < tonumber(ARGV[4]) then
  redis.call('EXPIRE', KEYS[3], ARGV[4])
end
return 1
`;

// Same guard as PROMOTE: only the caller that deletes the old session stores the new one.
const ROTATE = `
if redis.call('DEL', KEYS[1]) == 0 then
  return 0
end
redis.call('SET', KEYS[2], ARGV[1], 'EX', ARGV[2])
redis.call('SREM', KEYS[3], ARGV[3])
redis.call('SADD', KEYS[3], ARGV[4])
if redis.call('TTL', KEYS[3]) < tonumber(ARGV[5]) then
  redis.call('EXPIRE', KEYS[3], ARGV[5])
end
return 1
`;

// The stored shape of `sess:*`.
const serialize = (record: SessionRecord): string =>
  JSON.stringify({
    usuario_id: record.usuarioId,
    nombre: record.nombre,
    roles: record.roles,
    estado: record.estado,
    amr: record.amr,
    sesion_ref: record.sesionRef,
    csrf_secret: record.csrfSecret,
    creada_en: record.creadaEn,
    expira_absoluta: record.expiraAbsoluta,
  });

// The index lives as long as its newest session can.
const indexTtlOf = (record: SessionRecord): number =>
  Math.ceil((record.expiraAbsoluta - record.creadaEn) / 1000);

const REMOVE = `
redis.call('DEL', KEYS[1])
redis.call('SREM', KEYS[2], ARGV[1])
return 1
`;

// One script: a session added between the read and the delete cannot survive the index.
const REVOKE_USER = `
for _, hash in ipairs(redis.call('SMEMBERS', KEYS[1])) do
  redis.call('DEL', 'sess:' .. hash)
end
redis.call('DEL', KEYS[1])
return 1
`;

// Rewrites the factor in place; KEEPTTL leaves the clock of the presession untouched.
const UPDATE_FACTOR = `
local raw = redis.call('GET', KEYS[1])
if not raw then
  return 0
end
local record = cjson.decode(raw)
record['siguiente_factor'] = ARGV[1]
redis.call('SET', KEYS[1], cjson.encode(record), 'KEEPTTL')
return 1
`;

export class RedisSessionRepository implements SessionRepository {
  constructor(private readonly redis: Redis) {}

  async savePresession(hash: string, record: PresessionRecord, ttl: number): Promise<void> {
    const stored = {
      usuario_ref: record.usuarioRef,
      sesion_ref: record.sesionRef,
      siguiente_factor: record.siguienteFactor,
      creada_en: record.creadaEn,
    };
    await this.redis.set(presessionKey(hash), JSON.stringify(stored), 'EX', ttl);
  }

  async findPresession(hash: string): Promise<PresessionRecord | null> {
    const raw = await this.redis.get(presessionKey(hash));
    if (!raw) {
      return null;
    }
    const stored = JSON.parse(raw);
    return {
      usuarioRef: stored.usuario_ref,
      sesionRef: stored.sesion_ref,
      siguienteFactor: stored.siguiente_factor,
      creadaEn: stored.creada_en,
    };
  }

  async updatePresessionFactor(presidHash: string, factor: NextFactor): Promise<boolean> {
    const result = await this.redis.eval(UPDATE_FACTOR, 1, presessionKey(presidHash), factor);
    return result === 1;
  }

  async promote(
    presidHash: string,
    sidHash: string,
    record: SessionRecord,
    ttl: number,
  ): Promise<boolean> {
    const result = await this.redis.eval(
      PROMOTE,
      3,
      presessionKey(presidHash),
      sessionKey(sidHash),
      userKey(record.usuarioId),
      serialize(record),
      ttl,
      sidHash,
      indexTtlOf(record),
    );
    return result === 1;
  }

  async rotate(
    oldSidHash: string,
    sidHash: string,
    record: SessionRecord,
    ttl: number,
  ): Promise<boolean> {
    const result = await this.redis.eval(
      ROTATE,
      3,
      sessionKey(oldSidHash),
      sessionKey(sidHash),
      userKey(record.usuarioId),
      serialize(record),
      ttl,
      oldSidHash,
      sidHash,
      indexTtlOf(record),
    );
    return result === 1;
  }

  async find(hash: string): Promise<SessionRecord | null> {
    const raw = await this.redis.get(sessionKey(hash));
    if (!raw) {
      return null;
    }
    const stored = JSON.parse(raw);
    return {
      usuarioId: stored.usuario_id,
      nombre: stored.nombre,
      roles: stored.roles,
      estado: stored.estado,
      amr: stored.amr,
      sesionRef: stored.sesion_ref,
      csrfSecret: stored.csrf_secret,
      creadaEn: stored.creada_en,
      expiraAbsoluta: stored.expira_absoluta,
    };
  }

  async remove(sidHash: string, usuarioId: string): Promise<void> {
    await this.redis.eval(REMOVE, 2, sessionKey(sidHash), userKey(usuarioId), sidHash);
  }

  async revokeUser(usuarioId: string): Promise<void> {
    await this.redis.eval(REVOKE_USER, 1, userKey(usuarioId));
  }

  async removePresession(presidHash: string): Promise<void> {
    await this.redis.del(presessionKey(presidHash));
  }

  // EXPIRE never recreates a key, so a revoked session stays revoked.
  async renew(hash: string, ttl: number): Promise<void> {
    await this.redis.expire(sessionKey(hash), ttl);
  }
}
