import { once } from 'node:events';
import type { NestExpressApplication } from '@nestjs/platform-express';
import type { Redis } from 'ioredis';
import request from 'supertest';
import { createApp } from '../../src/app';
import { createRedis } from '../../src/redis';

// CI provides a disposable Redis through REDIS_URL; there is no default on purpose.
function redisSettings() {
  if (!process.env.REDIS_URL) {
    throw new Error('REDIS_URL is required for integration tests');
  }
  const url = new URL(process.env.REDIS_URL);
  return { host: url.hostname, port: Number(url.port), password: url.password };
}

describe('health against a real Redis (R14)', () => {
  let redis: Redis;
  let app: NestExpressApplication;

  beforeAll(async () => {
    redis = createRedis(redisSettings());
    await once(redis, 'ready');
    app = await createApp({ redis, writeLog: () => undefined });
  });

  afterAll(async () => {
    await app?.close();
    redis?.disconnect();
  });

  it('R14 answers 200 while Redis is up and 503 once the connection is gone', async () => {
    const up = await request(app.getHttpServer()).get('/health');
    redis.disconnect();
    const down = await request(app.getHttpServer()).get('/health');

    expect(up.status).toBe(200);
    expect(up.body).toEqual({ status: 'ok' });
    expect(down.status).toBe(503);
    expect(down.body).toEqual({ status: 'error' });
  });
});
