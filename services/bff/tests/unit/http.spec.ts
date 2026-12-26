import type { NestExpressApplication } from '@nestjs/platform-express';
import request from 'supertest';
import { createApp } from '../../src/app';
import { InMemorySessionRepository } from '../support/in-memory-session.repository';

const REQ_ID = '55555555-5555-4555-8555-555555555555';

describe('scaffold HTTP behaviour (R11, R14, R15)', () => {
  let app: NestExpressApplication;
  let lines: string[];
  let ping: jest.Mock<Promise<string>, []>;

  beforeEach(async () => {
    lines = [];
    ping = jest.fn().mockResolvedValue('PONG');
    app = await createApp({
      redis: { ping },
      sessions: new InMemorySessionRepository(Date.now),
      appOrigin: 'https://plataforma.example',
      writeLog: (line) => lines.push(line),
    });
  });

  afterEach(async () => {
    await app.close();
  });

  const logEntries = () => lines.map((line) => JSON.parse(line) as Record<string, unknown>);

  it('R14 /health answers exactly {"status":"ok"} when Redis replies', async () => {
    const response = await request(app.getHttpServer()).get('/health');

    expect(response.status).toBe(200);
    expect(response.body).toEqual({ status: 'ok' });
    expect(ping).toHaveBeenCalled();
    expect(response.headers['x-powered-by']).toBeUndefined();
  });

  it('R14 /health answers 503 without details when Redis fails', async () => {
    ping.mockRejectedValue(new Error('connect ECONNREFUSED session-store:6379'));

    const response = await request(app.getHttpServer()).get('/health');

    expect(response.status).toBe(503);
    expect(response.body).toEqual({ status: 'error' });
    expect(lines.join('\n')).not.toContain('ECONNREFUSED');
  });

  it('R11 logs one JSON line per request with the incoming X-Request-Id', async () => {
    await request(app.getHttpServer()).get('/health').set('X-Request-Id', REQ_ID);

    expect(logEntries()).toEqual([
      expect.objectContaining({
        correlation_id: REQ_ID,
        method: 'GET',
        path: '/health',
        status: 200,
      }),
    ]);
  });

  it('R11 generates a correlation_id when X-Request-Id is missing or not a UUID', async () => {
    await request(app.getHttpServer()).get('/health');
    await request(app.getHttpServer()).get('/health').set('X-Request-Id', 'a"b {c}');
    await request(app.getHttpServer()).get('/health').set('X-Request-Id', 'req-123');

    const ids = logEntries().map((entry) => entry.correlation_id);
    expect(ids).toHaveLength(3);
    for (const id of ids) {
      expect(id).toMatch(/^[0-9a-f-]{36}$/);
    }
  });

  it('R11 never logs cookies, authorization, query strings or bodies', async () => {
    await request(app.getHttpServer())
      .post('/bff/unknown?nonce=query-secret')
      .set('Cookie', '__Host-sid=cookie-secret')
      .set('Authorization', 'Bearer token-secret')
      .set('X-CSRF-Token', 'csrf-secret')
      .send({ password: 'body-secret' });

    // The audit entry of the rejection and the request line.
    expect(logEntries().map((entry) => entry.level)).toEqual(['warn', 'info']);
    expect(lines.join('\n')).not.toMatch(
      /cookie-secret|token-secret|csrf-secret|query-secret|body-secret/,
    );
  });

  it('R14 a malformed JSON body gets a generic error', async () => {
    const response = await request(app.getHttpServer())
      // A presession route with its own origin, so that the body parser is reached.
      .post('/bff/auth/password')
      .set('Origin', 'https://plataforma.example')
      .set('Content-Type', 'application/json')
      .send('{"password": "body-secret');

    expect(response.status).toBe(400);
    expect(response.body).toEqual({ error: 'solicitud_invalida' });
    expect(lines.join('\n')).not.toContain('body-secret');
  });

  it.each(['/api', '/api-json', '/swagger', '/graphql'])(
    'R15 %s exposes no interactive documentation',
    async (path) => {
      const response = await request(app.getHttpServer()).get(path);

      expect(response.status).toBe(404);
      expect(response.text).not.toContain(path);
    },
  );
});
