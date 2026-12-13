import type { NestExpressApplication } from '@nestjs/platform-express';
import request from 'supertest';
import { createApp } from '../../src/app';

describe('scaffold HTTP behaviour (R11, R14, R15)', () => {
  let app: NestExpressApplication;
  let lines: string[];
  let ping: jest.Mock<Promise<void>, []>;

  beforeEach(async () => {
    lines = [];
    ping = jest.fn().mockResolvedValue(undefined);
    app = await createApp({
      database: { ping },
      writeLog: (line) => lines.push(line),
      bffUrl: 'http://127.0.0.1:1',
      authSvcUrl: 'http://127.0.0.1:1',
    });
  });

  afterEach(async () => {
    await app.close();
  });

  const logEntries = () => lines.map((line) => JSON.parse(line) as Record<string, unknown>);

  it('R14 /health answers exactly {"status":"ok"} when the database replies', async () => {
    const response = await request(app.getHttpServer()).get('/health');

    expect(response.status).toBe(200);
    expect(response.body).toEqual({ status: 'ok' });
    expect(ping).toHaveBeenCalled();
    expect(response.headers['x-powered-by']).toBeUndefined();
  });

  it('R14 /health answers 503 without details when the database fails', async () => {
    ping.mockRejectedValue(new Error('connect ECONNREFUSED admin-db:5432'));

    const response = await request(app.getHttpServer()).get('/health');

    expect(response.status).toBe(503);
    expect(response.body).toEqual({ status: 'error' });
    expect(lines.join('\n')).not.toContain('ECONNREFUSED');
  });

  it('R11 logs one JSON line per request with the incoming X-Request-Id', async () => {
    await request(app.getHttpServer()).get('/health').set('X-Request-Id', 'req-123');

    expect(logEntries()).toEqual([
      expect.objectContaining({
        correlation_id: 'req-123',
        method: 'GET',
        path: '/health',
        status: 200,
      }),
    ]);
  });

  it('R11 generates a correlation_id when X-Request-Id is missing or unsafe', async () => {
    await request(app.getHttpServer()).get('/health');
    await request(app.getHttpServer()).get('/health').set('X-Request-Id', 'a"b {c}');

    const ids = logEntries().map((entry) => entry.correlation_id);
    expect(ids).toHaveLength(2);
    for (const id of ids) {
      expect(id).toMatch(/^[0-9a-f-]{36}$/);
    }
  });

  it('R11 never logs authorization, cookies, query strings or bodies', async () => {
    await request(app.getHttpServer())
      .post('/unknown?nonce=query-secret')
      .set('Cookie', '__Host-sid=cookie-secret')
      .set('Authorization', 'Bearer token-secret')
      .send({ password: 'body-secret' });

    expect(logEntries()).toHaveLength(1);
    expect(lines.join('\n')).not.toMatch(/cookie-secret|token-secret|query-secret|body-secret/);
  });

  it('R15 GET /graphql without a token serves no landing page', async () => {
    const response = await request(app.getHttpServer()).get('/graphql');

    expect(response.status).toBe(401);
    expect(response.body).toEqual({ error: 'no_autorizado' });
  });

  it.each(['/api', '/api-json', '/swagger', '/playground'])(
    'R15 %s exposes nothing and answers a generic error',
    async (path) => {
      const response = await request(app.getHttpServer()).get(path);

      expect(response.status).toBe(404);
      expect(response.body).toEqual({ error: 'no_encontrado' });
    },
  );
});
