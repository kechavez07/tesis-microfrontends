import { createHash } from 'node:crypto';
import { once } from 'node:events';
import type { Redis } from 'ioredis';
import { createRedis } from '../../src/redis';
import { RedisSessionRepository } from '../../src/session/redis-session.repository';
import { SessionService } from '../../src/session/session.service';
import { identity, OTHER_USER_ID, presession, USER_ID } from '../support/identities';
import { redisSettings } from '../support/redis-settings';

const sha256 = (value: string) => createHash('sha256').update(value).digest('hex');

describe('sessions in a real Redis', () => {
  let redis: Redis;
  let service: SessionService;

  beforeAll(async () => {
    redis = createRedis(redisSettings());
    await once(redis, 'ready');
    service = new SessionService(new RedisSessionRepository(redis));
  });

  beforeEach(async () => {
    // The Redis used here is disposable (CI service or local test container).
    await redis.flushdb();
  });

  afterAll(() => {
    redis?.disconnect();
  });

  it('[SES-003] activation replaces presess:* with sess:* under a new hashed identifier', async () => {
    const presid = await service.createPresession(presession);
    expect(await redis.ttl(`presess:${sha256(presid)}`)).toBeGreaterThan(290);

    const sid = (await service.activate(presid, identity)) as string;

    expect(sid).not.toBe(presid);
    expect(await redis.exists(`presess:${sha256(presid)}`)).toBe(0);
    expect((await redis.keys('*')).sort()).toEqual(
      [`sess:${sha256(sid)}`, `user_sessions:${USER_ID}`].sort(),
    );
    expect(await redis.smembers(`user_sessions:${USER_ID}`)).toEqual([sha256(sid)]);
    const stored = (await redis.get(`sess:${sha256(sid)}`)) as string;
    expect(stored).not.toContain(sid);
    expect(JSON.parse(stored)).toMatchObject({
      usuario_id: USER_ID,
      estado: 'ACTIVA',
      roles: ['ESTUDIANTE'],
      amr: ['pwd', 'otp'],
      csrf_secret: expect.any(String),
      creada_en: expect.any(Number),
      expira_absoluta: expect.any(Number),
    });
    expect(await redis.ttl(`sess:${sha256(sid)}`)).toBeGreaterThan(890);
    expect(await redis.ttl(`sess:${sha256(sid)}`)).toBeLessThanOrEqual(900);
  });

  it('[SES-003] concurrent activations of one presession yield a single session', async () => {
    const presid = await service.createPresession(presession);

    const results = await Promise.all(
      Array.from({ length: 10 }, () => service.activate(presid, identity)),
    );

    expect(results.filter(Boolean)).toHaveLength(1);
    expect(await redis.keys('sess:*')).toHaveLength(1);
  });

  it('[SES-009][SES-012] revoking deletes sess:* and leaves the user index without it, once and idempotently', async () => {
    const [firstPresid, secondPresid] = [
      await service.createPresession(presession),
      await service.createPresession(presession),
    ];
    const first = (await service.activate(firstPresid, identity)) as string;
    const second = (await service.activate(secondPresid, identity)) as string;

    await service.revoke(first);
    await service.revoke(first);

    expect(await service.peek(first)).toBeNull();
    expect(await service.peek(second)).not.toBeNull();
    expect(await redis.smembers(`user_sessions:${USER_ID}`)).toEqual([sha256(second)]);
  });

  it('[SES-006] renews the inactivity TTL on touch', async () => {
    const presid = await service.createPresession(presession);
    const sid = (await service.activate(presid, identity)) as string;
    await redis.expire(`sess:${sha256(sid)}`, 10);

    await service.touch(sid);

    expect(await redis.ttl(`sess:${sha256(sid)}`)).toBeGreaterThan(890);
  });

  async function activateFor(usuarioId: string): Promise<string> {
    const presid = await service.createPresession({ ...presession, usuarioRef: usuarioId });
    return (await service.activate(presid, { ...identity, usuarioId })) as string;
  }

  it('[TOK-021] revokeUser deletes each sess:* of user_sessions:{id} and then the index, only theirs', async () => {
    const other = await activateFor(OTHER_USER_ID);
    const first = await activateFor(USER_ID);
    const second = await activateFor(USER_ID);
    const repository = new RedisSessionRepository(redis);

    await repository.revokeUser(USER_ID);
    await repository.revokeUser(USER_ID);

    expect((await redis.keys('*')).sort()).toEqual(
      [`sess:${sha256(other)}`, `user_sessions:${OTHER_USER_ID}`].sort(),
    );
    expect(await redis.exists(`sess:${sha256(first)}`, `sess:${sha256(second)}`)).toBe(0);
  });
  it('[AUT-016] moving a presession on keeps its TTL and its other fields', async () => {
    const presid = await service.createPresession({
      ...presession,
      siguienteFactor: 'CAMBIO_PASSWORD',
    });
    const key = `presess:${sha256(presid)}`;
    await redis.expire(key, 120);

    expect(await service.advancePresession(presid, 'CONFIGURAR_TOTP')).toBe(true);

    expect(await redis.ttl(key)).toBeLessThanOrEqual(120);
    expect(await redis.ttl(key)).toBeGreaterThan(100);
    expect(JSON.parse((await redis.get(key)) as string)).toMatchObject({
      usuario_ref: USER_ID,
      siguiente_factor: 'CONFIGURAR_TOTP',
      creada_en: expect.any(Number),
    });
  });

  it('[AUT-018] moving on a presession that is gone creates nothing', async () => {
    expect(await service.advancePresession('desconocida', 'TOTP')).toBe(false);
    expect(await redis.keys('*')).toEqual([]);
  });

  it('[SES-017] a PENDIENTE_ENROLAMIENTO session lives at most 15 minutes', async () => {
    const presid = await service.createPresession(presession);

    const sid = (await service.activate(presid, {
      ...identity,
      estado: 'PENDIENTE_ENROLAMIENTO',
    })) as string;

    expect(await redis.ttl(`sess:${sha256(sid)}`)).toBeLessThanOrEqual(900);
    expect(await redis.ttl(`user_sessions:${USER_ID}`)).toBeLessThanOrEqual(900);
  });
  it('[BIO-025] a short pending session does not shorten the index of a longer one', async () => {
    const active = await service.createPresession(presession);
    await service.activate(active, identity);
    const before = await redis.ttl(`user_sessions:${USER_ID}`);
    const pendingPresid = await service.createPresession(presession);

    await service.activate(pendingPresid, { ...identity, estado: 'PENDIENTE_ENROLAMIENTO' });

    expect(await redis.ttl(`user_sessions:${USER_ID}`)).toBeGreaterThanOrEqual(before - 1);
    expect(await redis.scard(`user_sessions:${USER_ID}`)).toBe(2);
  });

  it('[SES-018] enrolment swaps sess:* and its index entry, only once', async () => {
    const presid = await service.createPresession(presession);
    const pending = (await service.activate(presid, {
      ...identity,
      estado: 'PENDIENTE_ENROLAMIENTO',
    })) as string;

    const results = await Promise.all(
      Array.from({ length: 10 }, () => service.completeEnrolment(pending)),
    );

    const [sid, ...others] = results.filter((result): result is string => result !== null);
    expect(others).toEqual([]);
    expect(await redis.keys('sess:*')).toEqual([`sess:${sha256(sid)}`]);
    expect(await redis.smembers(`user_sessions:${USER_ID}`)).toEqual([sha256(sid)]);
    expect((await service.peek(sid))?.estado).toBe('ACTIVA');
    expect(await redis.ttl(`sess:${sha256(sid)}`)).toBeGreaterThan(890);
    expect(await redis.ttl(`user_sessions:${USER_ID}`)).toBeGreaterThan(8 * 3600 - 10);
  });
});
