import { createHash, generateKeyPairSync, randomUUID, type KeyObject } from 'node:crypto';
import type { NestExpressApplication } from '@nestjs/platform-express';
import request from 'supertest';
import { createApp } from '../../src/app';
import { SessionService } from '../../src/session/session.service';
import { identity, OTHER_USER_ID, presession, SESSION_REF, USER_ID } from '../support/identities';
import { FakeAuthSvc } from '../support/fake-auth-svc';
import { InMemorySessionRepository } from '../support/in-memory-session.repository';
import {
  InMemoryReplayStore,
  newKeyPair,
  readInternalToken,
  signAssertion,
} from '../support/tokens';

const ORIGIN = 'https://plataforma.example';
const NOW = Date.parse('2026-12-08T12:00:00.000Z');
const NOW_S = NOW / 1000;
const REQ_ID = '55555555-5555-4555-8555-555555555555';
const LOOPBACK = ['127.0.0.1', '::1', '::ffff:127.0.0.1'];
const COOKIE_ATTRS = 'HttpOnly; Secure; SameSite=Strict; Path=/';
const sha256 = (value: string): string => createHash('sha256').update(value).digest('hex');

describe('login, TOTP and logout over HTTP', () => {
  const internal = newKeyPair();
  const assertionKeys = newKeyPair();
  const authSvc = new FakeAuthSvc();
  let app: NestExpressApplication;
  let repository: InMemorySessionRepository;
  let service: SessionService;
  let replay: InMemoryReplayStore;
  let lines: string[];

  const start = async (trustedProxies: string[] = LOOPBACK): Promise<void> => {
    app = await createApp({
      redis: { ping: async () => 'PONG' },
      sessions: repository,
      now: () => NOW,
      appOrigin: ORIGIN,
      writeLog: (line) => lines.push(line),
      login: {
        authSvcUrl: authSvc.url,
        internalSigningKey: internal.privateKey,
        assertionPublicKey: assertionKeys.publicKey,
        assertionReplay: replay,
        trustedProxies,
      },
    });
  };

  beforeAll(() => authSvc.start());
  afterAll(() => authSvc.stop());
  beforeEach(async () => {
    lines = [];
    authSvc.requests.length = 0;
    repository = new InMemorySessionRepository(() => NOW);
    service = new SessionService(repository, () => NOW);
    replay = new InMemoryReplayStore();
    await start();
  });
  afterEach(() => app.close());

  const http = () => request(app.getHttpServer());
  const post = (path: string, body: unknown, headers: Record<string, string> = {}) =>
    http()
      .post(path)
      .set({ Origin: ORIGIN, 'Content-Type': 'application/json', ...headers })
      .send(JSON.stringify(body));
  const cookiesOf = (response: request.Response): string[] =>
    (response.headers['set-cookie'] as unknown as string[] | undefined) ?? [];
  const valueOf = (cookies: string[], name: string): string | undefined =>
    cookies
      .find((c) => c.startsWith(`${name}=`))
      ?.split(';')[0]
      .slice(name.length + 1);
  const assertion = (over: Partial<Parameters<typeof signAssertion>[0]> = {}) =>
    signAssertion({ key: assertionKeys.privateKey, iat: NOW_S, ...over });
  const bearer = (call: { headers: Record<string, unknown> }): string =>
    String(call.headers.authorization).replace('Bearer ', '');

  describe('POST /bff/auth/password', () => {
    const login = { email: 'persona@universidad.example', password: 'clave-ficticia-123' };
    const ok = (siguiente_factor = 'FACE') => ({
      status: 200,
      body: { usuario_ref: USER_ID, sesion_ref: SESSION_REF, siguiente_factor },
    });

    it('[AUT-001] creates a presession cookie and answers only the next factor', async () => {
      authSvc.on('POST /password', ok());

      const response = await post('/bff/auth/password', login);

      expect(response.status).toBe(200);
      expect(response.body).toEqual({ siguiente_factor: 'FACE' });
      const cookies = cookiesOf(response);
      expect(cookies).toHaveLength(1);
      expect(cookies[0]).toMatch(
        new RegExp(`^__Host-presid=[A-Za-z0-9_-]{43}; ${COOKIE_ATTRS}; Max-Age=300$`),
      );
      expect(valueOf(cookies, '__Host-sid')).toBeUndefined();
      const presid = valueOf(cookies, '__Host-presid') ?? '';
      expect(JSON.stringify(response.body)).not.toContain(SESSION_REF);
      // Only the hash of the identifier is stored (R1) and it points to the auth-svc session.
      expect([...repository.presessions.keys()]).toEqual([sha256(presid)]);
      expect([...repository.presessions.values()][0].value).toMatchObject({
        usuarioRef: USER_ID,
        sesionRef: SESSION_REF,
        siguienteFactor: 'FACE',
      });
    });

    it('[AUT-001] calls auth-svc with a fresh internal token: aud=auth-svc, sub=bff, no amr', async () => {
      authSvc.on('POST /password', ok());

      await post('/bff/auth/password', login, { 'X-Request-Id': REQ_ID });

      const [call] = authSvc.calls('POST /password');
      const { payload, protectedHeader } = await readInternalToken(
        bearer(call),
        internal.publicKey,
      );
      expect(protectedHeader).toMatchObject({ alg: 'ES256', typ: 'at+jwt' });
      expect(payload).toMatchObject({
        iss: 'https://bff.internal',
        aud: 'auth-svc',
        sub: 'bff',
        roles: [],
      });
      expect(payload).not.toHaveProperty('amr');
      expect((payload.exp ?? 0) - (payload.iat ?? 0)).toBeLessThanOrEqual(300);
      expect(call.headers['x-request-id']).toBe(REQ_ID);
      expect(call.body).toEqual({ ...login, ip: expect.any(String) });
    });

    it.each(['FACE', 'TOTP', 'CAMBIO_PASSWORD', 'CONFIGURAR_TOTP'])(
      '[AUT-003] relays the next factor %s decided by auth-svc',
      async (factor) => {
        authSvc.on('POST /password', ok(factor));

        const response = await post('/bff/auth/password', login);

        expect(response.body).toEqual({ siguiente_factor: factor });
      },
    );

    it('[AUT-004] answers the same generic 401 whatever auth-svc says, with no cookie', async () => {
      authSvc.on('POST /password', { status: 401, body: { error: 'cuenta_bloqueada' } });
      const blocked = await post('/bff/auth/password', login);
      authSvc.on('POST /password', { status: 401, body: { error: 'usuario_inexistente' } });
      const unknown = await post('/bff/auth/password', login);

      for (const response of [blocked, unknown]) {
        expect(response.status).toBe(401);
        expect(response.body).toEqual({ error: 'credenciales_invalidas' });
        expect(cookiesOf(response)).toEqual([]);
      }
      expect(blocked.text).toBe(unknown.text);
    });

    it('answers a generic 502 and no cookie when auth-svc fails, never a login', async () => {
      authSvc.on('POST /password', { status: 500, body: { detail: 'stack trace' } });

      const response = await post('/bff/auth/password', login);

      expect(response.status).toBe(502);
      expect(response.body).toEqual({ error: 'error_interno' });
      expect(cookiesOf(response)).toEqual([]);
    });

    it.each([
      {},
      { email: 'no-es-correo', password: 'x' },
      { email: login.email },
      { ...login, extra: 1 },
    ])('rejects an invalid body with 400 without calling auth-svc: %j', async (body) => {
      const response = await post('/bff/auth/password', body);

      expect(response.status).toBe(400);
      expect(response.body).toEqual({ error: 'solicitud_invalida' });
      expect(authSvc.requests).toHaveLength(0);
    });

    it('takes the IP from X-Forwarded-For only when the peer is the trusted proxy', async () => {
      authSvc.on('POST /password', ok());

      await post('/bff/auth/password', login, { 'X-Forwarded-For': '6.6.6.6, 203.0.113.9' });

      // The right-most entry is the one the trusted proxy appended; the client forged the rest.
      expect((authSvc.calls('POST /password')[0].body as { ip: string }).ip).toBe('203.0.113.9');
    });

    it.each([['X-Forwarded-For'], ['X-Real-IP'], ['Forwarded'], ['CF-Connecting-IP']])(
      'never takes the IP from a client-sent %s when the peer is not a trusted proxy',
      async (header) => {
        await app.close();
        await start([]);
        authSvc.on('POST /password', ok());

        await post('/bff/auth/password', login, {
          [header]: header === 'Forwarded' ? 'for=6.6.6.6' : '6.6.6.6',
        });

        const { ip } = authSvc.calls('POST /password')[0].body as { ip: string };
        expect(LOOPBACK).toContain(ip);
      },
    );

    it('[AUT-002] a presession cookie gives no access to GET /bff/session', async () => {
      authSvc.on('POST /password', ok());
      const login1 = await post('/bff/auth/password', login);

      const response = await http()
        .get('/bff/session')
        .set('Cookie', `__Host-presid=${valueOf(cookiesOf(login1), '__Host-presid')}`);

      expect(response.status).toBe(401);
    });
  });

  describe('POST /bff/auth/totp', () => {
    const profile = {
      usuario_id: USER_ID,
      nombre: 'Persona Ficticia',
      enrolamiento_requerido: false,
    };
    const code = { codigo: '123456' };

    const withPresession = async (
      siguienteFactor: 'TOTP' | 'FACE' | 'CAMBIO_PASSWORD' = 'TOTP',
    ) => {
      const presid = await service.createPresession({ ...presession, siguienteFactor });
      return { presid, cookie: `__Host-presid=${presid}` };
    };
    const grant = async (over: Partial<Parameters<typeof signAssertion>[0]> = {}) => {
      authSvc.on('POST /totp', { status: 200, body: { asercion: await assertion(over) } });
      authSvc.on('GET /perfil', { status: 200, body: profile });
    };

    it('[AUT-007] [SES-003] activates the session under a new identifier and drops the presession', async () => {
      const { presid, cookie } = await withPresession();
      await grant();

      const response = await post('/bff/auth/totp', code, { Cookie: cookie });

      expect(response.status).toBe(204);
      expect(response.text).toBe('');
      const cookies = cookiesOf(response);
      const sid = valueOf(cookies, '__Host-sid') ?? '';
      expect(cookies).toContain(`__Host-sid=${sid}; ${COOKIE_ATTRS}`);
      expect(cookies).toContain(`__Host-presid=; ${COOKIE_ATTRS}; Max-Age=0`);
      expect(sid).toMatch(/^[A-Za-z0-9_-]{43}$/);
      expect(sid).not.toBe(presid);
      expect(repository.presessions.size).toBe(0);
      const stored = [...repository.sessions.entries()];
      expect(stored.map(([hash]) => hash)).toEqual([sha256(sid)]);
      expect(stored[0][1].value).toMatchObject({
        usuarioId: USER_ID,
        nombre: 'Persona Ficticia',
        roles: ['ESTUDIANTE'],
        amr: ['pwd', 'otp'],
        estado: 'ACTIVA',
        sesionRef: SESSION_REF,
      });
      const session = await http().get('/bff/session').set('Cookie', `__Host-sid=${sid}`);
      expect(session.status).toBe(200);
      expect(session.body.estado).toBe('ACTIVA');
    });

    it('[SES-003] the old presession identifier is worthless afterwards (no fixation)', async () => {
      const { presid, cookie } = await withPresession();
      await grant();
      await post('/bff/auth/totp', code, { Cookie: cookie });

      const asSession = await http().get('/bff/session').set('Cookie', `__Host-sid=${presid}`);
      const again = await post('/bff/auth/totp', code, { Cookie: cookie });

      expect(asSession.status).toBe(401);
      expect(again.status).toBe(401);
    });

    it('[AUT-007] asks auth-svc with the presession identity: sub=usuario, aud=auth-svc, no amr', async () => {
      const { cookie } = await withPresession();
      await grant();

      await post('/bff/auth/totp', code, { Cookie: cookie, 'X-Request-Id': REQ_ID });

      const [call] = authSvc.calls('POST /totp');
      const { payload } = await readInternalToken(bearer(call), internal.publicKey);
      expect(payload).toMatchObject({ aud: 'auth-svc', sub: USER_ID, roles: [] });
      expect(payload).not.toHaveProperty('amr');
      expect(call.body).toEqual({
        sesion_ref: SESSION_REF,
        codigo: '123456',
        ip: expect.any(String),
      });
      expect(call.headers['x-request-id']).toBe(REQ_ID);
    });

    it('forwards a fresh UUID as X-Request-Id when the incoming one is not a UUID', async () => {
      const { cookie } = await withPresession();
      await grant();

      await post('/bff/auth/totp', code, { Cookie: cookie, 'X-Request-Id': 'not-a-uuid' });

      expect(authSvc.calls('POST /totp')[0].headers['x-request-id']).toMatch(/^[0-9a-f-]{36}$/);
    });

    it('fails closed with 502, no session and no cookie when GET /perfil fails', async () => {
      const { cookie } = await withPresession();
      await grant();
      authSvc.on('GET /perfil', { status: 500 });

      const response = await post('/bff/auth/totp', code, { Cookie: cookie });

      expect(response.status).toBe(502);
      expect(response.body).toEqual({ error: 'error_interno' });
      expect(cookiesOf(response)).toEqual([]);
      expect(repository.sessions.size).toBe(0);
    });

    it('fails closed when GET /perfil describes another user than the assertion', async () => {
      const { cookie } = await withPresession();
      await grant();
      authSvc.on('GET /perfil', { status: 200, body: { ...profile, usuario_id: OTHER_USER_ID } });

      const response = await post('/bff/auth/totp', code, { Cookie: cookie });

      expect(response.status).toBe(502);
      expect(repository.sessions.size).toBe(0);
    });

    it.each(['TOTP', 'FACE'] as const)(
      '[AUT-023] without an enrolled face, TOTP from a %s presession opens PENDIENTE_ENROLAMIENTO',
      async (factor) => {
        const { presid, cookie } = await withPresession(factor);
        await grant();
        authSvc.on('GET /perfil', {
          status: 200,
          body: { ...profile, enrolamiento_requerido: true },
        });

        const response = await post('/bff/auth/totp', code, { Cookie: cookie });

        expect(response.status).toBe(204);
        expect(response.text).toBe('');
        const cookies = cookiesOf(response);
        const sid = valueOf(cookies, '__Host-sid') ?? '';
        expect(cookies).toContain(`__Host-sid=${sid}; ${COOKIE_ATTRS}`);
        expect(cookies).toContain(`__Host-presid=; ${COOKIE_ATTRS}; Max-Age=0`);
        expect(sid).not.toBe(presid);
        expect(repository.presessions.size).toBe(0);
        expect(repository.sessions.get(sha256(sid))?.value).toMatchObject({
          amr: ['pwd', 'otp'],
          estado: 'PENDIENTE_ENROLAMIENTO',
          // 15 minutes at most, not the 8 hours of an ACTIVA session (SES-017).
          expiraAbsoluta: NOW + 900_000,
        });
        const session = await http().get('/bff/session').set('Cookie', `__Host-sid=${sid}`);
        expect(session.status).toBe(200);
        expect(session.body.estado).toBe('PENDIENTE_ENROLAMIENTO');
      },
    );

    it('[AUT-007] accepts TOTP from PENDIENTE_ROSTRO (alternative factor)', async () => {
      const { cookie } = await withPresession('FACE');
      await grant();

      expect((await post('/bff/auth/totp', code, { Cookie: cookie })).status).toBe(204);
    });

    it('[AUT-002] refuses a presession in another state with 403 and calls nobody', async () => {
      const { cookie } = await withPresession('CAMBIO_PASSWORD');

      const response = await post('/bff/auth/totp', code, { Cookie: cookie });

      expect(response.status).toBe(403);
      expect(authSvc.requests).toHaveLength(0);
    });

    it('answers 401 without a presession cookie and calls nobody', async () => {
      const response = await post('/bff/auth/totp', code);

      expect(response.status).toBe(401);
      expect(response.body).toEqual({ error: 'verificacion_no_superada' });
      expect(authSvc.requests).toHaveLength(0);
    });

    it.each([{ codigo: '12345' }, { codigo: 'abcdef' }, { codigo: 123456 }, {}])(
      'rejects an invalid code with 400 without calling auth-svc: %j',
      async (body) => {
        const { cookie } = await withPresession();

        const response = await post('/bff/auth/totp', body, { Cookie: cookie });

        expect(response.status).toBe(400);
        expect(authSvc.requests).toHaveLength(0);
      },
    );

    it('keeps the presession on a wrong code and says nothing more', async () => {
      const { cookie } = await withPresession();
      authSvc.on('POST /totp', {
        status: 401,
        body: { error: 'verificacion_no_superada', presesion_terminada: false },
      });

      const response = await post('/bff/auth/totp', code, { Cookie: cookie });

      expect(response.status).toBe(401);
      expect(response.body).toEqual({ error: 'verificacion_no_superada' });
      expect(cookiesOf(response)).toEqual([]);
      expect(repository.presessions.size).toBe(1);
    });

    it('deletes the presession and expires the cookie when auth-svc ends it', async () => {
      const { cookie } = await withPresession();
      authSvc.on('POST /totp', {
        status: 401,
        body: { error: 'verificacion_no_superada', presesion_terminada: true },
      });

      const response = await post('/bff/auth/totp', code, { Cookie: cookie });

      expect(response.status).toBe(401);
      expect(cookiesOf(response)).toEqual([`__Host-presid=; ${COOKIE_ATTRS}; Max-Age=0`]);
      expect(repository.presessions.size).toBe(0);
    });

    describe('assertion validation (ADR-0012)', () => {
      const wrongKey = newKeyPair().privateKey;
      const p384 = generateKeyPairSync('ec', { namedCurve: 'secp384r1' });
      const publicPem = Buffer.from(
        assertionKeys.publicKey.export({ type: 'spki', format: 'pem' }) as string,
      );
      const weakSecret = Buffer.from('a-secret-of-at-least-32-bytes-long!!');
      const cases: Array<[string, () => Promise<Partial<Parameters<typeof signAssertion>[0]>>]> = [
        ['typ is at+jwt', async () => ({ typ: 'at+jwt' })],
        ['aud is not bff', async () => ({ aud: 'auth-svc' })],
        ['iss is not auth-svc', async () => ({ iss: 'someone-else' })],
        ['it is expired', async () => ({ iat: NOW_S - 120 })],
        ['it lives more than 60 s', async () => ({ lifetime: 61 })],
        ['only one factor', async () => ({ amr: ['pwd'] })],
        ['no first factor', async () => ({ amr: ['otp', 'face'] })],
        ['unknown factor', async () => ({ amr: ['pwd', 'sms'] })],
        ['signed by another key', async () => ({ key: wrongKey as KeyObject })],
        // Algorithm confusion (ADR-0012, step 1): only ES256 is accepted.
        ['alg is HS256 keyed with the public key', async () => ({ alg: 'HS256', key: publicPem })],
        ['alg is HS256 with any secret', async () => ({ alg: 'HS256', key: weakSecret })],
        ['alg is ES384', async () => ({ alg: 'ES384', key: p384.privateKey })],
        ['alg is none', async () => ({ alg: 'none' })],
        ['iat is a year in the future', async () => ({ iat: NOW_S + 365 * 86400 })],
        ['iat is 10 s in the future', async () => ({ iat: NOW_S + 10 })],
        ['iat is older than 60 s', async () => ({ iat: NOW_S - 70 })],
        ['roles has an unknown value', async () => ({ roles: ['ESTUDIANTE', 'ROOT'] })],
        ['roles is a string', async () => ({ roles: 'ADMIN' })],
        ['roles is an object', async () => ({ roles: { 0: 'ADMIN' } })],
        ['roles is null', async () => ({ roles: null })],
        ['roles has a non-string item', async () => ({ roles: [1] })],
      ];

      it.each(cases)('rejects the login when %s, issuing no session', async (_name, build) => {
        const { cookie } = await withPresession();
        await grant(await build());

        const response = await post('/bff/auth/totp', code, { Cookie: cookie });

        expect(response.status).toBe(401);
        expect(response.body).toEqual({ error: 'verificacion_no_superada' });
        expect(valueOf(cookiesOf(response), '__Host-sid')).toBeUndefined();
        expect(repository.sessions.size).toBe(0);
      });

      it('does not burn the jti of an invalid assertion', async () => {
        const { cookie } = await withPresession();
        const jti = randomUUID();
        await grant({ jti, amr: ['pwd'] });

        await post('/bff/auth/totp', code, { Cookie: cookie });

        expect(replay.used.has(jti)).toBe(false);
      });

      it.each([-4, 0, 4])('accepts a small clock skew (iat %i s from now)', async (offset) => {
        const { cookie } = await withPresession();
        await grant({ iat: NOW_S + offset });

        const response = await post('/bff/auth/totp', code, { Cookie: cookie });

        expect(response.status).toBe(204);
      });

      it.each([0, 4])(
        'stores the jti for at most 60 s plus the tolerance (iat +%i s)',
        async (offset) => {
          const { cookie } = await withPresession();
          const jti = randomUUID();
          await grant({ jti, iat: NOW_S + offset });

          await post('/bff/auth/totp', code, { Cookie: cookie });

          expect(replay.ttls.get(jti)).toBeGreaterThan(0);
          expect(replay.ttls.get(jti)).toBeLessThanOrEqual(65);
        },
      );

      it('rejects a replayed assertion (jti already consumed)', async () => {
        const jti = randomUUID();
        const first = await withPresession();
        await grant({ jti });
        const ok = await post('/bff/auth/totp', code, { Cookie: first.cookie });
        const second = await withPresession();

        const replayed = await post('/bff/auth/totp', code, { Cookie: second.cookie });

        expect(ok.status).toBe(204);
        expect(replayed.status).toBe(401);
        expect(repository.sessions.size).toBe(1);
      });

      it('rejects an assertion about another user than the presession owner', async () => {
        const { cookie } = await withPresession();
        await grant({ sub: '99999999-9999-4999-8999-999999999999' });

        const response = await post('/bff/auth/totp', code, { Cookie: cookie });

        expect(response.status).toBe(401);
        expect(repository.sessions.size).toBe(0);
      });
    });
  });

  describe('POST /bff/auth/logout', () => {
    const signedIn = async () => {
      const presid = await service.createPresession(presession);
      const sid = (await service.activate(presid, identity)) ?? 'no-session-id';
      const csrf = (await service.peek(sid))?.csrfSecret ?? 'no-session';
      return { sid, headers: { Cookie: `__Host-sid=${sid}`, 'X-CSRF-Token': csrf } };
    };

    it('[SES-009][SES-012] deletes the session, expires the cookie and asks auth-svc to record the revocation', async () => {
      const { sid, headers } = await signedIn();
      authSvc.on(`POST /sesiones/${SESSION_REF}/revocacion`, { status: 204 });

      const response = await post('/bff/auth/logout', {}, headers);

      expect(response.status).toBe(204);
      expect(cookiesOf(response)).toEqual([`__Host-sid=; ${COOKIE_ATTRS}; Max-Age=0`]);
      expect(repository.sessions.size).toBe(0);
      const [call] = authSvc.calls(`POST /sesiones/${SESSION_REF}/revocacion`);
      expect(call.body).toEqual({ motivo: 'LOGOUT' });
      const { payload } = await readInternalToken(bearer(call), internal.publicKey);
      expect(payload).toMatchObject({
        aud: 'auth-svc',
        sub: USER_ID,
        roles: ['ESTUDIANTE'],
        amr: ['pwd', 'otp'],
      });
      // Every tab shares the cookie, so every tab is now unauthenticated (SES-009, SES-010).
      const other = await http().get('/bff/session').set('Cookie', `__Host-sid=${sid}`);
      expect(other.status).toBe(401);
    });

    const revocation = `POST /sesiones/${SESSION_REF}/revocacion`;
    const logout = (headers: Record<string, string>) =>
      post('/bff/auth/logout', {}, { ...headers, 'X-Request-Id': REQ_ID });
    const expectLocalLogout = (
      response: request.Response,
      { sid, headers }: Awaited<ReturnType<typeof signedIn>>,
    ) => {
      expect(response.status).toBe(204);
      expect(cookiesOf(response)).toEqual([`__Host-sid=; ${COOKIE_ATTRS}; Max-Age=0`]);
      expect(repository.sessions.has(sha256(sid))).toBe(false);
      expect(lines.map((line) => JSON.parse(line) as unknown)).toContainEqual(
        expect.objectContaining({
          level: 'error',
          correlation_id: REQ_ID,
          sesion_ref: SESSION_REF,
        }),
      );
      const logged = lines.join('\n');
      const [call] = authSvc.calls(revocation);
      for (const secret of [sid, headers['X-CSRF-Token'], bearer(call)]) {
        expect(logged).not.toContain(secret);
      }
    };

    it('[SES-013] closes the session when auth-svc answers 5xx and logs its sesion_ref', async () => {
      const session = await signedIn();
      authSvc.on(revocation, { status: 503, body: { detail: 'stack trace' } });

      const response = await logout(session.headers);

      expectLocalLogout(response, session);
    });

    it('[SES-013] closes the session when auth-svc never answers, after at most 5 s', async () => {
      const session = await signedIn();
      authSvc.on(revocation, 'hang');
      const startedAt = performance.now();

      const response = await logout(session.headers);

      const waitedMs = performance.now() - startedAt;
      process.stdout.write(`logout waited ${Math.round(waitedMs)} ms for a silent auth-svc\n`);
      expect(waitedMs).toBeGreaterThanOrEqual(4900);
      expect(waitedMs).toBeLessThan(6000);
      expectLocalLogout(response, session);
    }, 10_000);

    it('[SES-009] leaves other users sessions alone', async () => {
      const mine = await signedIn();
      const otherPresid = await service.createPresession({
        ...presession,
        usuarioRef: 'u-2',
        sesionRef: 'r-2',
      });
      await service.activate(otherPresid, { ...identity, usuarioId: 'u-2' });
      authSvc.on(`POST /sesiones/${SESSION_REF}/revocacion`, { status: 204 });

      await post('/bff/auth/logout', {}, mine.headers);

      expect(repository.sessions.size).toBe(1);
    });

    it('[SES-010] answers a real 401 without a session, and calls nobody', async () => {
      const response = await post('/bff/auth/logout', {});

      expect(response.status).toBe(401);
      expect(authSvc.requests).toHaveLength(0);
    });

    it('[SES-004] a wrong CSRF token revokes nothing', async () => {
      const { headers } = await signedIn();

      const response = await post('/bff/auth/logout', {}, { ...headers, 'X-CSRF-Token': 'wrong' });

      expect(response.status).toBe(403);
      expect(repository.sessions.size).toBe(1);
      expect(authSvc.requests).toHaveLength(0);
    });
  });
});
