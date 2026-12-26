import { Controller, Post } from '@nestjs/common';
import type { NestExpressApplication } from '@nestjs/platform-express';
import request from 'supertest';
import { createApp } from '../../src/app';
import { SessionService } from '../../src/session/session.service';
import { identity, presession } from '../support/identities';
import { InMemorySessionRepository } from '../support/in-memory-session.repository';

const ORIGIN = 'https://plataforma.example';

const reached: string[] = [];

// Probe handlers on paths whose real handlers arrive with #64 and #69.
@Controller('bff/auth')
class ProbeController {
  @Post('password')
  password(): void {
    reached.push('password');
  }

  @Post('face/verify')
  verify(): void {
    reached.push('face/verify');
  }
}

// The router must tell paths apart exactly as the CSRF middleware does (SES-004, R6).
describe('routing matches the CSRF middleware', () => {
  let app: NestExpressApplication;
  let cookie: string;
  let csrf: string;

  beforeEach(async () => {
    reached.length = 0;
    const repository = new InMemorySessionRepository(Date.now);
    const service = new SessionService(repository);
    app = await createApp(
      {
        redis: { ping: async () => 'PONG' },
        sessions: repository,
        appOrigin: ORIGIN,
        writeLog: () => undefined,
      },
      [ProbeController],
    );
    const presid = await service.createPresession(presession);
    const sid = (await service.activate(presid, identity)) as string;
    cookie = `__Host-sid=${sid}`;
    csrf = (await service.peek(sid))?.csrfSecret as string;
  });

  afterEach(async () => {
    await app.close();
  });

  // A valid session and token: only the router stands between the request and a handler.
  const post = (path: string, type: string) =>
    request(app.getHttpServer())
      .post(path)
      .set({ Origin: ORIGIN, Cookie: cookie, 'X-CSRF-Token': csrf, 'Content-Type': type })
      .send('{}');

  it('[SES-004] the exact paths reach their handlers', async () => {
    await post('/bff/auth/password', 'application/json');
    await post('/bff/auth/face/verify', 'multipart/form-data; boundary=x');

    expect(reached).toEqual(['password', 'face/verify']);
  });

  it.each([
    '/bff/auth/face/Verify',
    '/BFF/auth/face/verify/',
    '/bff/auth/password/',
    '/bff/auth/PASSWORD',
  ])('[SES-004] the variant %s reaches no handler', async (path) => {
    const response = await post(path, 'application/json');

    expect(reached).toEqual([]);
    expect(response.status).toBe(404);
  });

  it.each(['/BFF/session', '/bff/session/'])(
    'bff-auth.yaml#paths GET %s is not the session route',
    async (path) => {
      const response = await request(app.getHttpServer()).get(path).set('Cookie', cookie);

      expect(response.status).toBe(404);
    },
  );
});
