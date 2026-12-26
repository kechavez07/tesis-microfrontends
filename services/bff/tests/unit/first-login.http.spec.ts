import { createHash } from 'node:crypto';
import { Controller, Get, Post } from '@nestjs/common';
import type { NestExpressApplication } from '@nestjs/platform-express';
import request from 'supertest';
import { createApp } from '../../src/app';
import type { NextFactor } from '../../src/session/session.repository';
import { SessionService } from '../../src/session/session.service';
import { identity, presession, SESSION_REF, USER_ID } from '../support/identities';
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
const MINUTE = 60_000;
const SECRET_URI = 'otpauth://totp/Plataforma:persona?secret=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP';
const NEW_PASSWORD = 'una-clave-nueva-ficticia';
const OLD_PASSWORD = 'clave-temporal-ficticia';
const sha256 = (value: string): string => createHash('sha256').update(value).digest('hex');

let probeRuns = 0;
@Controller('bff')
class ProbeController {
  @Get('prueba-no-listada')
  probe(): { ok: true } {
    probeRuns += 1;
    return { ok: true };
  }

  @Post('prueba-no-listada')
  probePost(): { ok: true } {
    probeRuns += 1;
    return { ok: true };
  }
}

describe('first login over HTTP (#239)', () => {
  const internal = newKeyPair();
  const assertionKeys = newKeyPair();
  const authSvc = new FakeAuthSvc();
  const domain = new FakeAuthSvc();
  let app: NestExpressApplication;
  let repository: InMemorySessionRepository;
  let service: SessionService;
  let clock: number;
  let lines: string[];

  beforeAll(async () => {
    await authSvc.start();
    await domain.start();
  });
  afterAll(async () => {
    await authSvc.stop();
    await domain.stop();
  });
  beforeEach(async () => {
    clock = NOW;
    lines = [];
    probeRuns = 0;
    authSvc.requests.length = 0;
    domain.requests.length = 0;
    repository = new InMemorySessionRepository(() => clock);
    service = new SessionService(repository, () => clock);
    app = await createApp(
      {
        redis: { ping: async () => 'PONG' },
        sessions: repository,
        now: () => clock,
        appOrigin: ORIGIN,
        writeLog: (line) => lines.push(line),
        login: {
          authSvcUrl: authSvc.url,
          internalSigningKey: internal.privateKey,
          assertionPublicKey: assertionKeys.publicKey,
          assertionReplay: new InMemoryReplayStore(),
          trustedProxies: [],
        },
        graphql: {
          services: { admin: domain.url, academico: domain.url, biblioteca: domain.url },
          introspection: false,
        },
      },
      [ProbeController],
    );
  });
  afterEach(() => app.close());

  const http = () => request(app.getHttpServer());
  const post = (path: string, body: unknown = {}, headers: Record<string, string> = {}) =>
    http()
      .post(path)
      .set({ Origin: ORIGIN, 'Content-Type': 'application/json', ...headers })
      .send(JSON.stringify(body));
  const cookiesOf = (response: request.Response): string[] =>
    (response.headers['set-cookie'] as unknown as string[] | undefined) ?? [];
  const bearer = (call: { headers: Record<string, unknown> }): string =>
    String(call.headers.authorization).replace('Bearer ', '');

  /** A presession waiting for `factor`; returns its cookie header. */
  const waiting = async (factor: NextFactor): Promise<{ presid: string; cookie: string }> => {
    const presid = await service.createPresession({ ...presession, siguienteFactor: factor });
    return { presid, cookie: `__Host-presid=${presid}` };
  };

  /** A session in PENDIENTE_ENROLAMIENTO, as confirming the first TOTP leaves it. */
  const pending = async () => {
    const { presid } = await waiting('CONFIGURAR_TOTP');
    const sid = (await service.activate(presid, {
      ...identity,
      estado: 'PENDIENTE_ENROLAMIENTO',
    })) as string;
    const csrf = repository.sessions.get(sha256(sid))?.value.csrfSecret as string;
    return {
      sid,
      csrf,
      cookie: `__Host-sid=${sid}`,
      headers: { Cookie: `__Host-sid=${sid}`, 'X-CSRF-Token': csrf },
    };
  };

  const active = async () => {
    const { presid } = await waiting('TOTP');
    const sid = (await service.activate(presid, identity)) as string;
    const csrf = repository.sessions.get(sha256(sid))?.value.csrfSecret as string;
    return { sid, csrf, headers: { Cookie: `__Host-sid=${sid}`, 'X-CSRF-Token': csrf } };
  };

  describe('POST /bff/auth/password/cambio', () => {
    const body = { password_actual: OLD_PASSWORD, password_nueva: NEW_PASSWORD };

    it.each([
      ['CONFIGURAR_TOTP', 'CONFIGURAR_TOTP'],
      ['TOTP', 'TOTP'],
    ])(
      '[AUT-016] answers %s, moves the presession on without renewing it and sets no sid',
      async (answer, factor) => {
        const { presid, cookie } = await waiting('CAMBIO_PASSWORD');
        const before = repository.presessions.get(sha256(presid))?.expiresAt;
        clock += 60_000;
        authSvc.on('POST /password/cambio', { status: 200, body: { siguiente_factor: answer } });

        const response = await post('/bff/auth/password/cambio', body, { Cookie: cookie });

        expect(response.status).toBe(200);
        expect(response.body).toEqual({ siguiente_factor: factor });
        expect(cookiesOf(response).join()).not.toContain('__Host-sid');
        const stored = repository.presessions.get(sha256(presid));
        expect(stored?.value.siguienteFactor).toBe(factor);
        expect(stored?.expiresAt).toBe(before);
        const [call] = authSvc.calls('POST /password/cambio');
        expect(call.body).toEqual({ sesion_ref: SESSION_REF, ...body, ip: expect.any(String) });
        const { payload } = await readInternalToken(bearer(call), internal.publicKey);
        expect(payload).toMatchObject({ aud: 'auth-svc', sub: USER_ID, roles: [] });
        expect(payload).not.toHaveProperty('amr');
      },
    );

    it.each([
      ['equal to the current one', OLD_PASSWORD.padEnd(12, 'x')],
      ['of 11 characters', 'a'.repeat(11)],
      ['of 257 characters', 'a'.repeat(257)],
    ])('[AUT-017] a new password %s is 400 and nothing changes', async (_name, nueva) => {
      const { presid, cookie } = await waiting('CAMBIO_PASSWORD');
      // auth-svc is the one that compares with the current password.
      authSvc.on('POST /password/cambio', { status: 400, body: { error: 'solicitud_invalida' } });

      const response = await post(
        '/bff/auth/password/cambio',
        { password_actual: OLD_PASSWORD.padEnd(12, 'x'), password_nueva: nueva },
        { Cookie: cookie },
      );

      expect(response.status).toBe(400);
      expect(response.body).toEqual({ error: 'solicitud_invalida' });
      expect(repository.presessions.get(sha256(presid))?.value.siguienteFactor).toBe(
        'CAMBIO_PASSWORD',
      );
    });

    it('[AUT-017] a malformed body or a password out of range never reaches auth-svc', async () => {
      const { cookie } = await waiting('CAMBIO_PASSWORD');

      for (const bad of [
        { password_actual: OLD_PASSWORD, password_nueva: 'a'.repeat(11) },
        { password_actual: OLD_PASSWORD, password_nueva: 'a'.repeat(257) },
        { password_actual: '', password_nueva: NEW_PASSWORD },
        { password_nueva: NEW_PASSWORD },
        { ...body, extra: 1 },
      ]) {
        const response = await post('/bff/auth/password/cambio', bad, { Cookie: cookie });
        expect(response.status).toBe(400);
      }
      expect(authSvc.requests).toHaveLength(0);
    });

    it('[AUT-018] a wrong current password is a generic 401 and the presession stays alive', async () => {
      const { presid, cookie } = await waiting('CAMBIO_PASSWORD');
      authSvc.on('POST /password/cambio', {
        status: 401,
        body: { error: 'x', presesion_terminada: false },
      });

      const response = await post('/bff/auth/password/cambio', body, { Cookie: cookie });

      expect(response.status).toBe(401);
      expect(response.body).toEqual({ error: 'credenciales_invalidas' });
      expect(cookiesOf(response)).toEqual([]);
      expect(repository.presessions.has(sha256(presid))).toBe(true);
    });

    it('[AUT-018] a blocked account deletes the presession and expires the cookie', async () => {
      const { presid, cookie } = await waiting('CAMBIO_PASSWORD');
      authSvc.on('POST /password/cambio', {
        status: 401,
        body: { error: 'x', presesion_terminada: true },
      });

      const response = await post('/bff/auth/password/cambio', body, { Cookie: cookie });

      expect(response.status).toBe(401);
      expect(response.body).toEqual({ error: 'credenciales_invalidas' });
      expect(cookiesOf(response)[0]).toMatch(/^__Host-presid=; .*Max-Age=0$/);
      expect(repository.presessions.has(sha256(presid))).toBe(false);
    });

    it('R11 the passwords are never logged', async () => {
      const { cookie } = await waiting('CAMBIO_PASSWORD');
      authSvc.on('POST /password/cambio', { status: 200, body: { siguiente_factor: 'TOTP' } });

      await post('/bff/auth/password/cambio', body, { Cookie: cookie });

      expect(lines.join('\n')).not.toContain(NEW_PASSWORD);
      expect(lines.join('\n')).not.toContain(OLD_PASSWORD);
    });

    it('[AUT-018] no presession cookie or an unknown one is 401', async () => {
      expect((await post('/bff/auth/password/cambio', body)).status).toBe(401);
      const unknown = await post('/bff/auth/password/cambio', body, {
        Cookie: '__Host-presid=desconocida',
      });
      expect(unknown.status).toBe(401);
      expect(cookiesOf(unknown)[0]).toMatch(/^__Host-presid=; .*Max-Age=0$/);
      expect(authSvc.requests).toHaveLength(0);
    });

    it('[AUT-016] a bad Origin is 403 before anything is read', async () => {
      const { cookie } = await waiting('CAMBIO_PASSWORD');

      const response = await post('/bff/auth/password/cambio', body, {
        Cookie: cookie,
        Origin: 'https://otro.example',
      });

      expect(response.status).toBe(403);
      expect(authSvc.requests).toHaveLength(0);
    });
  });

  describe('state checks (AUT-019)', () => {
    const routes: Array<[string, unknown, NextFactor[]]> = [
      [
        '/bff/auth/password/cambio',
        { password_actual: 'a', password_nueva: 'b'.repeat(12) },
        ['CAMBIO_PASSWORD'],
      ],
      ['/bff/auth/totp/configuracion', {}, ['CONFIGURAR_TOTP']],
      ['/bff/auth/totp/configuracion/confirmacion', { codigo: '123456' }, ['CONFIGURAR_TOTP']],
    ];
    const factors: NextFactor[] = ['FACE', 'TOTP', 'CAMBIO_PASSWORD', 'CONFIGURAR_TOTP'];

    it.each(
      routes.flatMap(([path, body, allowed]) =>
        factors.filter((f) => !allowed.includes(f)).map((f) => [path, f, body] as const),
      ),
    )(
      '[AUT-019] %s with a presession waiting for %s is 403 and calls nothing',
      async (path, factor, body) => {
        const { presid, cookie } = await waiting(factor);

        const response = await post(path, body, { Cookie: cookie });

        expect(response.status).toBe(403);
        expect(response.body).toEqual({ error: 'prohibido' });
        expect(authSvc.requests).toHaveLength(0);
        expect(repository.presessions.has(sha256(presid))).toBe(true);
      },
    );

    it.each(['/bff/auth/totp', '/bff/auth/face/challenge'])(
      '[AUT-019] %s with a presession waiting for a password change or TOTP setup is 403',
      async (path) => {
        for (const factor of ['CAMBIO_PASSWORD', 'CONFIGURAR_TOTP'] as const) {
          const { cookie } = await waiting(factor);
          const response = await post(path, { codigo: '123456' }, { Cookie: cookie });
          expect(response.status).toBe(403);
        }
        expect(authSvc.requests).toHaveLength(0);
      },
    );
  });

  describe('POST /bff/auth/totp/configuracion', () => {
    it('[AUT-020] relays the provisional otpauth URI, never cached, never logged', async () => {
      const { cookie } = await waiting('CONFIGURAR_TOTP');
      authSvc.on('POST /totp/configuracion', { status: 200, body: { otpauth_uri: SECRET_URI } });

      const response = await post('/bff/auth/totp/configuracion', {}, { Cookie: cookie });

      expect(response.status).toBe(200);
      expect(response.body).toEqual({ otpauth_uri: SECRET_URI });
      expect(response.headers['cache-control']).toBe('no-store');
      expect(lines.join('\n')).not.toContain('JBSWY3DP');
      const [call] = authSvc.calls('POST /totp/configuracion');
      expect(call.body).toEqual({ sesion_ref: SESSION_REF });
      const { payload } = await readInternalToken(bearer(call), internal.publicKey);
      expect(payload).toMatchObject({ aud: 'auth-svc', sub: USER_ID });
    });

    it('[AUT-020] a reply that is not an otpauth URI is a generic 502', async () => {
      const { cookie } = await waiting('CONFIGURAR_TOTP');
      authSvc.on('POST /totp/configuracion', { status: 200, body: { otpauth_uri: 'https://x' } });

      const response = await post('/bff/auth/totp/configuracion', {}, { Cookie: cookie });

      expect(response.status).toBe(502);
      expect(JSON.stringify(response.body)).not.toContain('https://x');
    });

    it('[AUT-016] a user who already has TOTP (auth-svc 403) gets 403', async () => {
      const { cookie } = await waiting('CONFIGURAR_TOTP');
      authSvc.on('POST /totp/configuracion', { status: 403, body: { error: 'prohibido' } });

      const response = await post('/bff/auth/totp/configuracion', {}, { Cookie: cookie });

      expect(response.status).toBe(403);
      expect(response.body).toEqual({ error: 'prohibido' });
    });

    it('[AUT-022] an account blocked elsewhere deletes the presession and expires the cookie', async () => {
      const { presid, cookie } = await waiting('CONFIGURAR_TOTP');
      authSvc.on('POST /totp/configuracion', {
        status: 401,
        body: { error: 'x', presesion_terminada: true },
      });

      const response = await post('/bff/auth/totp/configuracion', {}, { Cookie: cookie });

      expect(response.status).toBe(401);
      expect(cookiesOf(response)[0]).toMatch(/^__Host-presid=; .*Max-Age=0$/);
      expect(repository.presessions.has(sha256(presid))).toBe(false);
    });
  });

  describe('POST /bff/auth/totp/configuracion/confirmacion', () => {
    const confirm = (cookie: string, codigo = '123456') =>
      post('/bff/auth/totp/configuracion/confirmacion', { codigo }, { Cookie: cookie });
    const assertion = () =>
      signAssertion({ key: assertionKeys.privateKey, iat: NOW / 1000, amr: ['pwd', 'otp'] });

    it('[AUT-021] a valid code opens a PENDIENTE_ENROLAMIENTO session under a new id', async () => {
      const { presid, cookie } = await waiting('CONFIGURAR_TOTP');
      authSvc.on('POST /totp/configuracion/confirmacion', {
        status: 200,
        body: { asercion: await assertion() },
      });
      authSvc.on('GET /perfil', {
        status: 200,
        body: { usuario_id: USER_ID, nombre: 'Persona Ficticia', enrolamiento_requerido: true },
      });

      const response = await confirm(cookie);

      expect(response.status).toBe(204);
      expect(response.text).toBe('');
      const cookies = cookiesOf(response);
      expect(cookies[0]).toMatch(
        /^__Host-sid=[A-Za-z0-9_-]{43}; HttpOnly; Secure; SameSite=Strict; Path=\/$/,
      );
      expect(cookies[1]).toMatch(/^__Host-presid=; .*Max-Age=0$/);
      const sid = cookies[0].split(';')[0].slice('__Host-sid='.length);
      expect(sid).not.toBe(presid);
      expect(repository.presessions.has(sha256(presid))).toBe(false);
      const stored = repository.sessions.get(sha256(sid));
      expect(stored?.value).toMatchObject({
        estado: 'PENDIENTE_ENROLAMIENTO',
        amr: ['pwd', 'otp'],
        usuarioId: USER_ID,
        expiraAbsoluta: NOW + 15 * MINUTE,
      });
      // The profile call carries the session state, never ACTIVA.
      const [profile] = authSvc.calls('GET /perfil');
      const { payload } = await readInternalToken(bearer(profile), internal.publicKey);
      expect(payload).toMatchObject({ aud: 'auth-svc', sub: USER_ID, amr: ['pwd', 'otp'] });
      // The same presession cannot be used again.
      expect((await confirm(cookie)).status).toBe(401);
      const session = await http().get('/bff/session').set('Cookie', `__Host-sid=${sid}`);
      expect(session.body).toMatchObject({ estado: 'PENDIENTE_ENROLAMIENTO' });
    });

    it('[AUT-021] an assertion without the otp factor is rejected and opens nothing', async () => {
      const { presid, cookie } = await waiting('CONFIGURAR_TOTP');
      authSvc.on('POST /totp/configuracion/confirmacion', {
        status: 200,
        body: {
          asercion: await signAssertion({
            key: assertionKeys.privateKey,
            iat: NOW / 1000,
            amr: ['pwd'],
          }),
        },
      });

      const response = await confirm(cookie);

      expect(response.status).toBe(401);
      expect(cookiesOf(response).join()).not.toContain('__Host-sid');
      expect(repository.sessions.size).toBe(0);
      expect(repository.presessions.has(sha256(presid))).toBe(true);
    });

    it('[AUT-022] a wrong code is a generic 401 without sid; the fifth failure expires the presession', async () => {
      const { presid, cookie } = await waiting('CONFIGURAR_TOTP');
      authSvc.on('POST /totp/configuracion/confirmacion', {
        status: 401,
        body: { error: 'x', presesion_terminada: false },
      });

      const wrong = await confirm(cookie, '000000');

      expect(wrong.status).toBe(401);
      expect(wrong.body).toEqual({ error: 'verificacion_no_superada' });
      expect(cookiesOf(wrong)).toEqual([]);
      expect(repository.presessions.has(sha256(presid))).toBe(true);

      authSvc.on('POST /totp/configuracion/confirmacion', {
        status: 401,
        body: { error: 'x', presesion_terminada: true },
      });
      const last = await confirm(cookie, '000000');
      expect(cookiesOf(last)[0]).toMatch(/^__Host-presid=; .*Max-Age=0$/);
      expect(repository.presessions.has(sha256(presid))).toBe(false);
      expect(repository.sessions.size).toBe(0);
    });

    it('[AUT-022] a malformed code is 400 and never reaches auth-svc', async () => {
      const { cookie } = await waiting('CONFIGURAR_TOTP');

      for (const codigo of ['12345', '1234567', 'abcdef']) {
        expect((await confirm(cookie, codigo)).status).toBe(400);
      }
      expect(authSvc.requests).toHaveLength(0);
    });
  });

  describe('PENDIENTE_ENROLAMIENTO allow list', () => {
    it('[SES-015] the three GraphQL endpoints answer 403, not 401, and the session survives', async () => {
      const { headers, cookie } = await pending();

      for (const module of ['admin', 'academico', 'biblioteca']) {
        const response = await post(`/graphql/${module}`, { query: '{ __typename }' }, headers);
        expect(response.status).toBe(403);
        expect(response.body).toEqual({ error: 'prohibido' });
      }

      const session = await http().get('/bff/session').set('Cookie', cookie);
      expect(session.status).toBe(200);
      expect(session.body.estado).toBe('PENDIENTE_ENROLAMIENTO');
      expect(domain.requests).toHaveLength(0);
    });

    it('[SES-016] anything outside the exact list is 403 and its handler does not run', async () => {
      const { headers } = await pending();

      const blocked = [
        http().get('/bff/prueba-no-listada').set(headers),
        post('/bff/prueba-no-listada', {}, headers),
        post('/graphql/admin', { query: '{ a }' }, headers),
        post('/bff/auth/consentimiento/revocacion', {}, headers),
        post('/bff/auth/totp', { codigo: '123456' }, headers),
        post('/bff/auth/face/challenge', {}, headers),
        http().get('/bff/session/').set(headers),
        http()
          .post('/bff/session')
          .set({ Origin: ORIGIN, 'Content-Type': 'application/json', ...headers }),
      ];
      for (const attempt of blocked) {
        const response = await attempt;
        expect(response.status).toBe(403);
        expect(response.body).toEqual({ error: 'prohibido' });
      }
      expect(probeRuns).toBe(0);
      expect(authSvc.requests).toHaveLength(0);
    });

    it('[SES-016] the six listed routes do reach their handler', async () => {
      const { headers } = await pending();
      authSvc.on('GET /condiciones/vigente', { status: 200, body: { version: 'v1', texto: 't' } });
      authSvc.on('POST /consentimiento', { status: 204 });
      authSvc.on('POST /face/enroll/challenge', { status: 403 });
      authSvc.on('POST /face/enroll', { status: 403 });
      authSvc.on('POST /sesiones/' + SESSION_REF + '/revocacion', { status: 204 });
      const reached = [
        await http().get('/bff/session').set(headers),
        await http().get('/bff/auth/condiciones').set(headers),
        await post('/bff/auth/condiciones/aceptacion', { version: 'v1' }, headers),
        await post('/bff/auth/face/enroll/challenge', {}, headers),
        await post('/bff/auth/logout', {}, headers),
      ];
      expect(reached.map((r) => r.status)).toEqual([200, 200, 204, 403, 204]);
      // face/enroll takes multipart and is covered by face.http.spec; here only the gate matters.
      const enroll = await http()
        .post('/bff/auth/face/enroll')
        .set({ Origin: ORIGIN, ...headers })
        .field('x', 'y');
      expect(enroll.status).not.toBe(403);
    });

    it('[SES-017] expires 15 minutes after creation even with activity', async () => {
      const { sid, cookie } = await pending();
      for (let minute = 1; minute < 15; minute += 1) {
        clock = NOW + minute * MINUTE;
        expect((await http().get('/bff/session').set('Cookie', cookie)).status).toBe(200);
        const ttl = (repository.sessions.get(sha256(sid))?.expiresAt ?? 0) - clock;
        expect(ttl).toBeLessThanOrEqual(15 * MINUTE - minute * MINUTE);
      }

      clock = NOW + 15 * MINUTE;

      expect((await http().get('/bff/session').set('Cookie', cookie)).status).toBe(401);
    });

    it('[SES-016] an ACTIVA session is not limited by the list', async () => {
      const { headers } = await active();

      const response = await http().get('/bff/prueba-no-listada').set(headers);

      expect(response.status).toBe(200);
    });
  });

  describe('conditions and consent', () => {
    it('[BIO-024] GET /bff/auth/condiciones relays only version and text', async () => {
      const { cookie } = await pending();
      authSvc.on('GET /condiciones/vigente', {
        status: 200,
        body: { version: '2026-1', texto: 'Texto', interno: 'x' },
      });

      const response = await http().get('/bff/auth/condiciones').set('Cookie', cookie);

      expect(response.status).toBe(200);
      expect(response.body).toEqual({ version: '2026-1', texto: 'Texto' });
      const [call] = authSvc.calls('GET /condiciones/vigente');
      const { payload } = await readInternalToken(bearer(call), internal.publicKey);
      expect(payload).toMatchObject({ aud: 'auth-svc', sub: USER_ID, amr: ['pwd', 'otp'] });
    });

    it('[BIO-024] reading the conditions without a session is 401 and with ACTIVA is 403', async () => {
      expect((await http().get('/bff/auth/condiciones')).status).toBe(401);
      const { headers } = await active();

      const response = await http().get('/bff/auth/condiciones').set(headers);

      expect(response.status).toBe(403);
      expect(authSvc.requests).toHaveLength(0);
    });

    it('[BIO-024] accepting the current version is 204 and the session stays pending', async () => {
      const { headers, sid } = await pending();
      authSvc.on('POST /consentimiento', { status: 204 });

      const response = await post(
        '/bff/auth/condiciones/aceptacion',
        { version: '2026-1' },
        headers,
      );

      expect(response.status).toBe(204);
      const [call] = authSvc.calls('POST /consentimiento');
      expect(call.body).toEqual({
        sesion_ref: SESSION_REF,
        version: '2026-1',
        ip: expect.any(String),
      });
      expect(repository.sessions.get(sha256(sid))?.value.estado).toBe('PENDIENTE_ENROLAMIENTO');
    });

    it('[BIO-024] another version is 400 solicitud_invalida', async () => {
      const { headers } = await pending();
      authSvc.on('POST /consentimiento', { status: 400, body: { error: 'x' } });

      const response = await post(
        '/bff/auth/condiciones/aceptacion',
        { version: 'vieja' },
        headers,
      );

      expect(response.status).toBe(400);
      expect(response.body).toEqual({ error: 'solicitud_invalida' });
    });

    it('[BIO-024] a malformed body never reaches auth-svc; no CSRF is 403; ACTIVA is 403', async () => {
      const { headers, cookie } = await pending();
      for (const bad of [
        {},
        { version: '' },
        { version: 'x'.repeat(33) },
        { version: 'a', x: 1 },
      ]) {
        expect((await post('/bff/auth/condiciones/aceptacion', bad, headers)).status).toBe(400);
      }
      expect(
        (await post('/bff/auth/condiciones/aceptacion', { version: 'a' }, { Cookie: cookie }))
          .status,
      ).toBe(403);
      const act = await active();
      expect(
        (await post('/bff/auth/condiciones/aceptacion', { version: 'a' }, act.headers)).status,
      ).toBe(403);
      expect(authSvc.requests).toHaveLength(0);
    });
  });

  describe('POST /bff/auth/consentimiento/revocacion', () => {
    it('[BIO-025] revokes every session of the user and expires the cookie', async () => {
      const first = await active();
      const second = await active();
      authSvc.on('POST /consentimiento/revocacion', { status: 204 });

      const response = await post('/bff/auth/consentimiento/revocacion', {}, first.headers);

      expect(response.status).toBe(204);
      expect(cookiesOf(response)[0]).toMatch(/^__Host-sid=; .*Max-Age=0$/);
      expect(repository.sessions.size).toBe(0);
      expect((await http().get('/bff/session').set('Cookie', second.headers.Cookie)).status).toBe(
        401,
      );
      const [call] = authSvc.calls('POST /consentimiento/revocacion');
      expect(call.body).toEqual({ sesion_ref: SESSION_REF, ip: expect.any(String) });
      // Two audiences, one token each (R4): auth-svc forwards the bio-svc one.
      const own = await readInternalToken(bearer(call), internal.publicKey);
      const bio = await readInternalToken(String(call.headers['x-token-bio']), internal.publicKey);
      expect(own.payload.aud).toBe('auth-svc');
      expect(bio.payload.aud).toBe('bio-svc');
    });

    it('[BIO-025] without CSRF it is 403 and nothing changes', async () => {
      const { cookie } = await active().then((a) => ({ cookie: a.headers.Cookie }));

      const response = await post('/bff/auth/consentimiento/revocacion', {}, { Cookie: cookie });

      expect(response.status).toBe(403);
      expect(repository.sessions.size).toBe(1);
      expect(authSvc.requests).toHaveLength(0);
    });

    it('[BIO-026] when auth-svc does not answer nothing is revoked and the answer is 503', async () => {
      const { headers } = await active();
      authSvc.on('POST /consentimiento/revocacion', { status: 500, body: { error: 'x' } });

      const response = await post('/bff/auth/consentimiento/revocacion', {}, headers);

      expect(response.status).toBe(503);
      expect(response.body).toEqual({ error: 'intente_mas_tarde' });
      expect(repository.sessions.size).toBe(1);
    });
  });
});
