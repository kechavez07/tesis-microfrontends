import type { Redis } from 'ioredis';
import type { AssertionReplayStore } from './login.dependencies';

/** `SET jti:<jti> 1 NX EX <ttl>`: atomic, so exactly one caller consumes a given `jti`. */
export class RedisAssertionReplayStore implements AssertionReplayStore {
  constructor(private readonly redis: Redis) {}

  async consume(jti: string, ttlSeconds: number): Promise<boolean> {
    return (await this.redis.set(`jti:${jti}`, '1', 'EX', ttlSeconds, 'NX')) === 'OK';
  }
}
