import type { NestExpressApplication } from '@nestjs/platform-express';
import request from 'supertest';
import { createApp } from '../../src/app';
import { loadDbConfig } from '../../src/config';
import { createDatabase, type Database } from '../../src/database';

describe('health against a real PostgreSQL (R14)', () => {
  const settings = loadDbConfig(process.env);
  const open: { app: NestExpressApplication; database: Database }[] = [];

  const start = async (overrides: Partial<typeof settings> = {}) => {
    const database = createDatabase({ ...settings, ...overrides });
    const app = await createApp({
      database,
      writeLog: () => undefined,
      bffUrl: 'http://127.0.0.1:1',
      authSvcUrl: 'http://127.0.0.1:1',
    });
    open.push({ app, database });
    return app;
  };

  afterAll(async () => {
    for (const { app, database } of open) {
      await app.close();
      await database.close();
    }
  });

  it('R14 answers 200 while the database is reachable', async () => {
    const app = await start();

    const response = await request(app.getHttpServer()).get('/health');

    expect(response.status).toBe(200);
    expect(response.body).toEqual({ status: 'ok' });
  });

  it.each([
    ['nothing listens on the port', { port: 1 }],
    ['the password is wrong', { password: 'wrong-password' }],
  ])('R14 answers 503 without details when %s', async (_case, overrides) => {
    const app = await start(overrides);

    const response = await request(app.getHttpServer()).get('/health');

    expect(response.status).toBe(503);
    expect(response.body).toEqual({ status: 'error' });
  });
});
