import type { NestExpressApplication } from '@nestjs/platform-express';
import request from 'supertest';
import { createApp } from '../../src/app';
import { SessionService } from '../../src/session/session.service';
import { FakeAuthSvc, type Reply } from '../support/fake-auth-svc';
import { identity, OTHER_USER_ID, presession, SESSION_REF, USER_ID } from '../support/identities';
import { InMemorySessionRepository } from '../support/in-memory-session.repository';
import { InMemoryReplayStore, newKeyPair, readInternalToken } from '../support/tokens';

const ORIGIN = 'https://plataforma.example';
const NOW = Date.parse('2026-12-14T12:00:00.000Z');
const REQ_ID = '55555555-5555-4555-8555-555555555555';
const LOGIN = '/bff/auth/face/challenge';
const ENROLL = '/bff/auth/face/enroll/challenge';

/** `Reto` of auth-svc.yaml and bff-auth.yaml; fictitious values. */
const challenge = {
  challenge_id: '66666666-6666-4666-8666-666666666666',
  nonce: 'n'.repeat(43),
  instruccion: 'gire a la izquierda y parpadee',
  expira_en: '2026-12-14T12:01:00.000Z',
};
const issued: Reply = { status: 201, body: challenge };

describe('facial liveness challenges (/bff/auth/face)', () => {
  const internal = newKeyPair();
  const authSvc = new FakeAuthSvc();
  let app: NestExpressApplication;
  let repository: InMemorySessionRepository;
  let service: SessionService;
  let lines: string[];

  beforeAll(() => authSvc.start());
  afterAll(() => authSvc.stop());
  beforeEach(async () => {
    lines = [];
    authSvc.requests.length = 0;
    authSvc.on('POST /face/challenge', issued);
    authSvc.on('POST /face/enroll/challenge', issued);
    repository = new InMemorySessionRepository(() => NOW);
    service = new SessionService(repository, () => NOW);
    app = await createApp({
      redis: { ping: async () => 'PONG' },
      sessions: repository,
      now: () => NOW,
      appOrigin: ORIGIN,
      writeLog: (line) => lines.push(line),
      login: {
        authSvcUrl: authSvc.url,
        internalSigningKey: internal.privateKey,
        assertionPublicKey: newKeyPair().publicKey,
        assertionReplay: new InMemoryReplayStore(),
        trustedProxies: [],
      },
    });
  });
  afterEach(() => app.close());

  // bff-auth.yaml: no request body, but the CSRF rules still ask for a JSON Content-Type.
  const post = (path: string, headers: Record<string, string> = {}) =>
    request(app.getHttpServer())
      .post(path)
      .set({ Origin: ORIGIN, 'Content-Type': 'application/json', ...headers });
  const pending = async (siguienteFactor: 'FACE' | 'TOTP' = 'FACE') => {
    const presid = await service.createPresession({ ...presession, siguienteFactor });
    return { Cookie: `__Host-presid=${presid}` };
  };
  const active = async (amr = ['pwd', 'otp']) => {
    const presid = await service.createPresession(presession);
    const sid = (await service.activate(presid, { ...identity, amr })) ?? '';
    const record = await service.peek(sid);
    return { Cookie: `__Host-sid=${sid}`, 'X-CSRF-Token': record?.csrfSecret ?? '' };
  };
  const claims = async (token: unknown) =>
    (await readInternalToken(String(token).replace('Bearer ', ''), internal.publicKey)).payload;
  const tokensOf = async (route: string) => {
    const [call] = authSvc.calls(route);
    return {
      call,
      auth: await claims(call.headers.authorization),
      bio: await claims(call.headers['x-token-bio']),
    };
  };

  describe('POST /bff/auth/face/challenge', () => {
    it('[BIO-001] a presession waiting for the face gets the challenge', async () => {
      const response = await post(LOGIN, await pending());

      expect(response.status).toBe(201);
      expect(response.body).toEqual(challenge);
      expect(response.headers['cache-control']).toBe('no-store');
      expect(response.headers['set-cookie']).toBeUndefined();
    });

    it('[BIO-001] sends sesion_ref and one token per audience, without amr', async () => {
      const headers = await pending();

      await post(LOGIN, { ...headers, 'X-Request-Id': REQ_ID });

      const { call, auth, bio } = await tokensOf('POST /face/challenge');
      expect(call.body).toEqual({ sesion_ref: SESSION_REF });
      expect(call.headers['x-request-id']).toBe(REQ_ID);
      expect(call.headers.cookie).toBeUndefined();
      expect([auth.aud, bio.aud]).toEqual(['auth-svc', 'bio-svc']);
      expect([auth.sub, bio.sub]).toEqual([USER_ID, USER_ID]);
      expect([auth.amr, bio.amr]).toEqual([undefined, undefined]);
    });

    it('R4 nothing the browser sends reaches auth-svc', async () => {
      await post(LOGIN, await pending()).send({ sesion_ref: OTHER_USER_ID });

      expect(authSvc.calls('POST /face/challenge')[0]?.body).toEqual({ sesion_ref: SESSION_REF });
    });

    it.each([
      ['no cookie', 401, 'no_autenticado', async () => ({})],
      ['an unknown presession', 401, 'no_autenticado', async () => ({ Cookie: '__Host-presid=x' })],
      ['a presession waiting for TOTP', 403, 'prohibido', async () => pending('TOTP')],
    ])('[BIO-001] %s is %s and nothing is asked', async (_, status, error, headers) => {
      const response = await post(LOGIN, await headers());

      expect(response.status).toBe(status);
      expect(response.body).toEqual({ error });
      expect(authSvc.requests).toEqual([]);
    });

    it('[BIO-028] a revoked consent is a 403 and the presession survives for TOTP', async () => {
      authSvc.on('POST /face/challenge', { status: 403, body: { error: 'prohibido' } });

      const response = await post(LOGIN, await pending());

      expect(response.status).toBe(403);
      expect(response.body).toEqual({ error: 'prohibido' });
      expect(repository.presessions.size).toBe(1);
    });

    it('[BIO-009] a blocked account is a 429 with Retry-After', async () => {
      authSvc.on('POST /face/challenge', {
        status: 429,
        body: { error: 'intente_mas_tarde' },
        headers: { 'Retry-After': '30' },
      });

      const response = await post(LOGIN, await pending());

      expect(response.status).toBe(429);
      expect(response.body).toEqual({ error: 'intente_mas_tarde' });
      expect(response.headers['retry-after']).toBe('30');
    });
  });

  describe('POST /bff/auth/face/enroll/challenge', () => {
    it('[BIO-019] a session with amr pwd+otp gets the challenge, with its own tokens', async () => {
      const response = await post(ENROLL, await active());

      expect(response.status).toBe(201);
      expect(response.body).toEqual(challenge);
      expect(response.headers['cache-control']).toBe('no-store');
      const { call, auth, bio } = await tokensOf('POST /face/enroll/challenge');
      expect(call.body).toEqual({ sesion_ref: SESSION_REF });
      expect(call.headers['x-csrf-token']).toBeUndefined();
      expect([auth.aud, bio.aud]).toEqual(['auth-svc', 'bio-svc']);
      expect([auth.amr, bio.amr]).toEqual([
        ['pwd', 'otp'],
        ['pwd', 'otp'],
      ]);
    });

    it.each([
      ['no cookie', 401, async () => ({})],
      ['only a presession', 401, async () => pending()],
      ['a session with amr pwd+face', 403, async () => active(['pwd', 'face'])],
      ['a session without its CSRF token', 403, async () => ({ Cookie: (await active()).Cookie })],
    ])('[BIO-020] %s is %s and nothing is asked', async (_, status, headers) => {
      const response = await post(ENROLL, await headers());

      expect(response.status).toBe(status);
      expect(authSvc.requests).toEqual([]);
    });

    it('[BIO-021] without a current consent the answer is a generic 403', async () => {
      authSvc.on('POST /face/enroll/challenge', { status: 403, body: { error: 'x', why: 'y' } });

      const response = await post(ENROLL, await active());

      expect(response.status).toBe(403);
      expect(response.body).toEqual({ error: 'prohibido' });
    });

    it('[BIO-026] a pending deletion is a 503 intente_mas_tarde', async () => {
      authSvc.on('POST /face/enroll/challenge', { status: 503, body: { error: 'x' } });

      const response = await post(ENROLL, await active());

      expect(response.status).toBe(503);
      expect(response.body).toEqual({ error: 'intente_mas_tarde' });
    });
  });

  describe.each([
    [LOGIN, 'POST /face/challenge', () => pending()],
    [ENROLL, 'POST /face/enroll/challenge', () => active()],
  ])('R11, R14 on %s', (path, route, headers) => {
    it.each([
      ['a refused token', { status: 401, body: { error: 'no_autorizado' } }],
      ['a server error', { status: 500, body: { error: 'traceback' } }],
      ['a challenge without nonce', { status: 201, body: { ...challenge, nonce: undefined } }],
    ])('%s is a generic 502', async (_, reply) => {
      authSvc.on(route, reply);

      const response = await post(path, await headers());

      expect(response.status).toBe(502);
      expect(response.body).toEqual({ error: 'error_interno' });
    });

    it('R4 a text/plain request is a 403 and nothing is asked', async () => {
      const cookies = await headers();

      const response = await post(path, { ...cookies, 'Content-Type': 'text/plain' });

      expect(response.status).toBe(403);
      expect(response.body).toEqual({ error: 'prohibido' });
      expect(authSvc.requests).toEqual([]);
    });

    it('waits for auth-svc 5 s, not the time of a face inference', async () => {
      const cookies = await headers();
      const timeout = jest.spyOn(AbortSignal, 'timeout');

      await post(path, cookies);

      const waits = [...timeout.mock.calls];
      timeout.mockRestore();
      expect(waits).toEqual([[5000]]);
    });

    it('passes on only the four fields of Reto and never logs the nonce', async () => {
      authSvc.on(route, { status: 201, body: { ...challenge, usuario_ref: USER_ID } });

      const response = await post(path, await headers());

      expect(response.body).toEqual(challenge);
      expect(lines.join('\n')).not.toContain(challenge.nonce);
    });
  });
});
