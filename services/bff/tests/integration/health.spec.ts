import { once } from 'node:events';
import type { NestExpressApplication } from '@nestjs/platform-express';
import type { Redis } from 'ioredis';
import request from 'supertest';
import { createApp } from '../../src/app';
import { createRedis } from '../../src/redis';
import { RedisSessionRepository } from '../../src/session/redis-session.repository';
import { redisSettings } from '../support/redis-settings';

describe('health against a real Redis (R14)', () => {
  let redis: Redis;
  let app: NestExpressApplication;

  beforeAll(async () => {
    redis = createRedis(redisSettings());
    await once(redis, 'ready');
    const sessions = new RedisSessionRepository(redis);
    const appOrigin = 'https://plataforma.example';
    app = await createApp({ redis, sessions, appOrigin, writeLog: () => undefined });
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
