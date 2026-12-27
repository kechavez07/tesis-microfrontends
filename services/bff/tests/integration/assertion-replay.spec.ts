import { once } from 'node:events';
import type { Redis } from 'ioredis';
import { RedisAssertionReplayStore } from '../../src/auth/redis-assertion-replay.store';
import { createRedis } from '../../src/redis';
import { redisSettings } from '../support/redis-settings';

describe('assertion jti consumption in a real Redis (ADR-0012, step 5)', () => {
  let redis: Redis;
  let store: RedisAssertionReplayStore;

  beforeAll(async () => {
    redis = createRedis(redisSettings());
    await once(redis, 'ready');
    store = new RedisAssertionReplayStore(redis);
  });

  beforeEach(() => redis.flushdb());
  afterAll(() => {
    redis?.disconnect();
  });

  it('consumes a jti once, with SET NX EX', async () => {
    expect(await store.consume('jti-1', 60)).toBe(true);
    expect(await store.consume('jti-1', 60)).toBe(false);

    expect(await redis.get('jti:jti-1')).toBe('1');
    expect(await redis.ttl('jti:jti-1')).toBeGreaterThan(55);
  });

  it('lets exactly one of many concurrent consumers win', async () => {
    const results = await Promise.all(Array.from({ length: 20 }, () => store.consume('jti-2', 60)));

    expect(results.filter(Boolean)).toHaveLength(1);
  });

  it('treats different jti values independently', async () => {
    expect(await store.consume('a', 60)).toBe(true);
    expect(await store.consume('b', 60)).toBe(true);
  });
});
