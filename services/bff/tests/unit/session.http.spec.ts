import type { NestExpressApplication } from '@nestjs/platform-express';
import request from 'supertest';
import { createApp } from '../../src/app';
import { SessionService } from '../../src/session/session.service';
import { identity, presession, SESSION_REF, USER_ID } from '../support/identities';
import { InMemorySessionRepository } from '../support/in-memory-session.repository';

const ORIGIN = 'https://plataforma.example';
// The internal host differs on purpose: the own origin comes from APP_ORIGIN, never from Host.
const HOST = 'bff:3000';
const NOW = Date.parse('2026-12-08T12:00:00.000Z');
const MINUTE = 60_000;

const STORE_REQ_ID = '66666666-6666-4666-8666-666666666666';
const ORIGIN_REQ_ID = '77777777-7777-4777-8777-777777777777';

describe('session over HTTP', () => {
  let clock: number;
  let app: NestExpressApplication;
  let repository: InMemorySessionRepository;
  let service: SessionService;
  let lines: string[];

  beforeEach(async () => {
    lines = [];
    clock = NOW;
    repository = new InMemorySessionRepository(() => clock);
    service = new SessionService(repository, () => clock);
    app = await createApp({
      redis: { ping: async () => 'PONG' },
      sessions: repository,
      now: () => clock,
      appOrigin: ORIGIN,
      writeLog: (line) => lines.push(line),
    });
  });

  afterEach(async () => {
    await app.close();
  });

  const signIn = async () => {
    const presid = await service.createPresession(presession);
    // The fallbacks keep header values and assertions valid when no session was stored.
    const sid = (await service.activate(presid, identity)) ?? 'no-session-id';
    const csrf = (await service.peek(sid))?.csrfSecret ?? 'no-session';
    repository.calls = 0;
    return { presid, sid, csrf, cookie: `__Host-sid=${sid}` };
  };

  const http = () => request(app.getHttpServer());

  const post = (path: string, headers: Record<string, string>) =>
    http()
      .post(path)
      .set({ Host: HOST, Origin: ORIGIN, 'Content-Type': 'application/json', ...headers })
      .send('{}');

  const audit = () =>
    lines
      .map((line) => JSON.parse(line) as Record<string, unknown>)
      .filter((entry) => entry.level === 'warn');

  describe('GET /bff/session', () => {
    it('[SES-002] returns profile, roles and CSRF token, never the identifier or a JWT', async () => {
      const { sid, csrf, cookie } = await signIn();

      const response = await http().get('/bff/session').set('Cookie', `other=1; ${cookie}`);

      expect(response.status).toBe(200);
      expect(response.headers['cache-control']).toBe('no-store');
      expect(response.body).toEqual({
        perfil: { usuarioId: USER_ID, nombre: 'Persona Ficticia' },
        roles: ['ESTUDIANTE'],
        csrfToken: csrf,
        estado: 'ACTIVA',
        expiraInactividadEn: new Date(NOW + 15 * 60_000).toISOString(),
        expiraAbsolutaEn: new Date(NOW + 8 * 3_600_000).toISOString(),
      });
      expect(response.text).not.toContain(sid);
      expect(response.text).not.toContain(SESSION_REF);
      expect(response.text).not.toMatch(/eyJ[A-Za-z0-9_-]+\./);
    });

    it('R14 answers a generic 401 without a cookie or with an unknown one', async () => {
      for (const cookie of ['', '__Host-sid=unknown', '__Host-sid=']) {
        const response = await http().get('/bff/session').set('Cookie', cookie);

        expect(response.status).toBe(401);
        expect(response.body).toEqual({ error: 'no_autenticado' });
      }
    });

    it('R1 a presession gives no access, whichever cookie name carries it', async () => {
      const presid = await service.createPresession(presession);

      for (const cookie of [`__Host-presid=${presid}`, `__Host-sid=${presid}`]) {
        const response = await http().get('/bff/session').set('Cookie', cookie);

        expect(response.status).toBe(401);
      }
    });

    it('R14 fails closed without details when the session store fails', async () => {
      const { cookie } = await signIn();
      repository.find = () => Promise.reject(new Error('ECONNREFUSED session-store:6379'));

      const response = await http().get('/bff/session').set('Cookie', cookie);

      expect(response.status).toBeGreaterThanOrEqual(500);
      expect(response.text).not.toMatch(/ECONNREFUSED|session-store/);
      expect(lines.join('\n')).not.toContain('ECONNREFUSED');
    });

    it('R11 never logs the session identifier or the CSRF token', async () => {
      const { sid, csrf, cookie } = await signIn();

      await http().get('/bff/session').set('Cookie', cookie);

      expect(lines.map((line) => JSON.parse(line) as unknown)).toEqual([
        expect.objectContaining({ path: '/bff/session', status: 200 }),
      ]);
      expect(lines[0]).not.toContain(sid);
      expect(lines[0]).not.toContain(csrf);
    });

    it('[SES-006] a request after 15 min without activity gets 401', async () => {
      const { cookie } = await signIn();
      clock += 15 * MINUTE;

      const response = await http().get('/bff/session').set('Cookie', cookie);

      expect(response.status).toBe(401);
    });

    it('[SES-007] 8 h after creation the next request gets 401 despite activity', async () => {
      const { cookie } = await signIn();
      const statuses = new Set<number>();
      while (clock + 10 * MINUTE < NOW + 8 * 60 * MINUTE) {
        clock += 10 * MINUTE;
        statuses.add((await http().get('/bff/session').set('Cookie', cookie)).status);
      }
      clock = NOW + 8 * 60 * MINUTE;

      const last = await http().get('/bff/session').set('Cookie', cookie);

      expect([...statuses]).toEqual([200]);
      expect(last.status).toBe(401);
    });
  });

  describe('CSRF protection', () => {
    it('[SES-004] POST /graphql/<module> with a valid cookie and no X-CSRF-Token is 403', async () => {
      const { cookie } = await signIn();

      const response = await post('/graphql/biblioteca', { Cookie: cookie });

      expect(response.status).toBe(403);
      expect(response.body).toEqual({ error: 'prohibido' });
      expect(audit()).toEqual([expect.objectContaining({ event: 'csrf_token_rejected' })]);
    });

    it('[SES-004] a wrong token or the token of another session is 403', async () => {
      const mine = await signIn();
      const other = await signIn();

      for (const token of ['wrong', other.csrf, `${mine.csrf}x`]) {
        const response = await post('/graphql/admin', {
          Cookie: mine.cookie,
          'X-CSRF-Token': token,
        });

        expect(response.status).toBe(403);
      }
    });

    it('[SES-004] the right token passes the check and reaches routing', async () => {
      const { cookie, csrf } = await signIn();

      const response = await post('/graphql/admin', { Cookie: cookie, 'X-CSRF-Token': csrf });

      // No GraphQL router yet (#95): 404 means the guard let the request through.
      expect(response.status).toBe(404);
    });

    it('[SES-004] rejected requests do not renew the inactivity window', async () => {
      const { cookie } = await signIn();
      const renew = jest.spyOn(repository, 'renew');

      await post('/graphql/admin', { Cookie: cookie });

      expect(renew).not.toHaveBeenCalled();
    });

    it('[SES-006] an accepted state-changing request renews the inactivity window', async () => {
      const { cookie, csrf } = await signIn();
      clock += 14 * MINUTE;
      await post('/graphql/admin', { Cookie: cookie, 'X-CSRF-Token': csrf });
      clock += 14 * MINUTE;

      const response = await http().get('/bff/session').set('Cookie', cookie);

      expect(response.status).toBe(200);
    });

    it('R14 a session store failure on a protected request is a generic 500', async () => {
      const { cookie, csrf } = await signIn();
      repository.find = () => Promise.reject(new Error('ECONNREFUSED session-store:6379'));

      const response = await post('/graphql/admin', { Cookie: cookie, 'X-CSRF-Token': csrf });

      expect(response.status).toBe(500);
      expect(response.body).toEqual({ error: 'error_interno' });
      expect(lines.join('\n')).not.toContain('ECONNREFUSED');
    });

    it('R11 R14 a session store failure is logged as a generic error event', async () => {
      const { sid, csrf, cookie } = await signIn();
      repository.find = () => Promise.reject(new Error('ECONNREFUSED session-store:6379'));

      await post('/graphql/admin', {
        Cookie: cookie,
        'X-CSRF-Token': csrf,
        'X-Request-Id': STORE_REQ_ID,
      });

      const errors = lines
        .map((line) => JSON.parse(line) as Record<string, unknown>)
        .filter((entry) => entry.level === 'error');
      // The exact set of fields: nothing from the exception or the request headers.
      expect(errors).toEqual([
        {
          time: expect.any(String),
          level: 'error',
          event: 'session_check_failed',
          correlation_id: STORE_REQ_ID,
          method: 'POST',
          path: '/graphql/admin',
        },
      ]);
      for (const secret of ['ECONNREFUSED', 'session-store', sid, csrf]) {
        expect(lines.join('\n')).not.toContain(secret);
      }
    });

    it.each(['/GraphQL/admin', '/BFF/auth/logout', '/bff/auth/logout/', '/anything'])(
      '[SES-004] the check cannot be skipped through the path %s',
      async (path) => {
        const { cookie } = await signIn();

        const response = await post(path, { Cookie: cookie });

        expect(response.status).toBe(403);
      },
    );

    it('R1 without a session a protected route is 401, also with a presession', async () => {
      const presid = await service.createPresession(presession);

      for (const cookie of ['', `__Host-presid=${presid}`]) {
        const response = await post('/graphql/academico', { Cookie: cookie });

        expect(response.status).toBe(401);
        expect(response.body).toEqual({ error: 'no_autenticado' });
      }
    });

    it.each([
      '/bff/auth/password',
      '/bff/auth/password/cambio',
      '/bff/auth/totp',
      '/bff/auth/totp/configuracion',
      '/bff/auth/totp/configuracion/confirmacion',
      '/bff/auth/face/challenge',
    ])('bff-auth.yaml#CSRF the presession route %s needs no CSRF token', async (path) => {
      const response = await post(path, {});

      // No handler yet (#64, #65): 404 means the guard let the request through.
      expect(response.status).toBe(404);
    });

    it.each(['text/plain', 'application/x-www-form-urlencoded', 'multipart/form-data'])(
      'bff-auth.yaml#Prohibido a state-changing request with Content-Type %s is 403',
      async (type) => {
        const { cookie, csrf } = await signIn();

        const response = await post('/graphql/admin', {
          Cookie: cookie,
          'X-CSRF-Token': csrf,
          'Content-Type': type,
        });

        expect(response.status).toBe(403);
        expect(repository.calls).toBe(0);
      },
    );

    it('R6 only the two facial capture routes take multipart', async () => {
      const { cookie, csrf } = await signIn();
      const headers = { 'Content-Type': 'multipart/form-data; boundary=x' };

      const verify = await post('/bff/auth/face/verify', headers);
      const enroll = await post('/bff/auth/face/enroll', {
        ...headers,
        Cookie: cookie,
        'X-CSRF-Token': csrf,
      });
      const enrollWithoutToken = await post('/bff/auth/face/enroll', {
        ...headers,
        Cookie: cookie,
      });
      const json = await post('/bff/auth/face/verify', {});

      expect([verify.status, enroll.status]).toEqual([404, 404]);
      expect([enrollWithoutToken.status, json.status]).toEqual([403, 403]);
    });
  });

  describe('Origin verification', () => {
    it.each([
      'https://evil.example',
      'http://plataforma.example',
      `${ORIGIN}.evil.example`,
      `${ORIGIN}:8443`,
      `${ORIGIN}/`,
      'https://Plataforma.example',
      'null',
    ])(
      '[SES-005] Origin %s is 403, audited and never reaches the session store',
      async (origin) => {
        const { cookie, csrf } = await signIn();

        const response = await post('/graphql/admin', {
          Cookie: cookie,
          'X-CSRF-Token': csrf,
          Origin: origin,
          'X-Request-Id': ORIGIN_REQ_ID,
        });

        expect(response.status).toBe(403);
        expect(response.body).toEqual({ error: 'prohibido' });
        expect(repository.calls).toBe(0);
        expect(audit()).toEqual([
          expect.objectContaining({ event: 'origin_rejected', correlation_id: ORIGIN_REQ_ID }),
        ]);
        expect(lines.join('\n')).not.toContain(csrf);
      },
    );

    it('[SES-005] an Origin that only matches the Host header is 403', async () => {
      const { cookie, csrf } = await signIn();

      const response = await post('/graphql/admin', {
        Cookie: cookie,
        'X-CSRF-Token': csrf,
        Host: 'evil.example',
        Origin: 'https://evil.example',
        'X-Forwarded-Host': 'evil.example',
      });

      expect(response.status).toBe(403);
      expect(repository.calls).toBe(0);
    });

    it('[SES-005] the configured Origin is accepted whatever the Host header says', async () => {
      const response = await post('/bff/auth/password', { Host: 'anything.internal' });

      // No handler yet (#64): 404 means the guard let the request through.
      expect(response.status).toBe(404);
    });

    it('[SES-005] a state-changing request without Origin is 403, also on presession routes', async () => {
      const response = await http()
        .post('/bff/auth/password')
        .set({ Host: HOST, 'Content-Type': 'application/json' })
        .send('{}');

      expect(response.status).toBe(403);
    });

    it.each(['put', 'patch', 'delete'] as const)(
      '[SES-005] %s is checked like POST',
      async (method) => {
        const client = http();

        const response = await client[method]('/bff/anything').set({
          Host: HOST,
          Origin: 'https://evil.example',
          'Content-Type': 'application/json',
        });

        expect(response.status).toBe(403);
      },
    );
  });
});
