import { createHash, randomBytes, randomUUID } from 'node:crypto';
import fs from 'node:fs';
import { request as httpRequest } from 'node:http';
import type { AddressInfo } from 'node:net';
import type { NestExpressApplication } from '@nestjs/platform-express';
import request from 'supertest';
import { createApp } from '../../src/app';
import { SessionService } from '../../src/session/session.service';
import { FakeAuthSvc, type Recorded } from '../support/fake-auth-svc';
import { identity, OTHER_USER_ID, presession, SESSION_REF, USER_ID } from '../support/identities';
import { InMemorySessionRepository } from '../support/in-memory-session.repository';
import {
  InMemoryReplayStore,
  newKeyPair,
  readInternalToken,
  signAssertion,
} from '../support/tokens';

const ORIGIN = 'https://plataforma.example';
const NOW = Date.parse('2026-12-13T12:00:00.000Z');
const NOW_S = NOW / 1000;
const REQ_ID = '55555555-5555-4555-8555-555555555555';
const CHALLENGE_ID = '66666666-6666-4666-8666-666666666666';
const NONCE = 'n'.repeat(43);
const BOUNDARY = 'synthetic-boundary';
const CONTENT_TYPE = `multipart/form-data; boundary=${BOUNDARY}`;
const MARKER = 'SYNTHETIC-FRAME';
const MAX_BYTES = 8_000_000; // Same figure as edge-proxy.
const sha256 = (value: string): string => createHash('sha256').update(value).digest('hex');

/** Never a real image: a JPEG magic number, a marker and random bytes (R8). */
const frame = (size = 256): Buffer =>
  Buffer.concat([Buffer.from([0xff, 0xd8, 0xff]), Buffer.from(MARKER), randomBytes(size)]);

interface Part {
  name: string;
  value: string | Buffer;
  type?: string;
}

const multipart = (parts: Part[]): Buffer =>
  Buffer.concat([
    ...parts.flatMap(({ name, value, type }) => {
      const file = Buffer.isBuffer(value);
      const filename = file ? '; filename="frame.jpg"' : '';
      const contentType = file ? `\r\nContent-Type: ${type ?? 'image/jpeg'}` : '';
      return [
        Buffer.from(
          `--${BOUNDARY}\r\nContent-Disposition: form-data; name="${name}"${filename}${contentType}\r\n\r\n`,
        ),
        Buffer.from(value),
        Buffer.from('\r\n'),
      ];
    }),
    Buffer.from(`--${BOUNDARY}--\r\n`),
  ]);

const fields: Part[] = [
  { name: 'challenge_id', value: CHALLENGE_ID },
  { name: 'nonce', value: NONCE },
];
const capture = (frames: Buffer[] = [frame(), frame()]): Buffer =>
  multipart([...fields, ...frames.map((value) => ({ name: 'frames', value }))]);

/** Reads what auth-svc got: its text fields and the bytes of each frame. */
const received = async (call: Recorded) => {
  const form = await new Response(new Uint8Array(call.raw), {
    headers: { 'Content-Type': String(call.headers['content-type']) },
  }).formData();
  const text: Record<string, string> = {};
  const frames: { type: string; bytes: Buffer }[] = [];
  for (const [name, value] of form) {
    if (typeof value === 'string') {
      text[name] = value;
    } else {
      frames.push({ type: value.type, bytes: Buffer.from(await value.arrayBuffer()) });
    }
  }
  return { text, frames };
};

/** auth-svc.yaml#CapturaFacial: the browser fields plus `sesion_ref` and `ip`. */
const expected = {
  sesion_ref: SESSION_REF,
  challenge_id: CHALLENGE_ID,
  nonce: NONCE,
  ip: expect.stringContaining('127.0.0.1') as string,
};

describe('facial capture relay (/bff/auth/face)', () => {
  const internal = newKeyPair();
  const assertionKeys = newKeyPair();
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
        assertionPublicKey: assertionKeys.publicKey,
        assertionReplay: new InMemoryReplayStore(),
        trustedProxies: [],
      },
      graphql: {
        services: { admin: authSvc.url, academico: authSvc.url, biblioteca: authSvc.url },
        introspection: false,
      },
    });
  });
  afterEach(() => app.close());

  const send = (path: string, body: Buffer, headers: Record<string, string> = {}) =>
    request(app.getHttpServer())
      .post(path)
      .set({ Origin: ORIGIN, 'Content-Type': CONTENT_TYPE, ...headers })
      // Write the bytes as they are: superagent would otherwise serialise the Buffer.
      .serialize((data: unknown) => data as string)
      .send(body as unknown as string);

  const pending = async (siguienteFactor: 'FACE' | 'TOTP' = 'FACE') => {
    const presid = await service.createPresession({ ...presession, siguienteFactor });
    return { presid, cookie: `__Host-presid=${presid}` };
  };
  const active = async (amr = ['pwd', 'otp']) => {
    const { presid } = await pending('TOTP');
    const sid = (await service.activate(presid, { ...identity, amr })) ?? '';
    const record = await service.peek(sid);
    return { Cookie: `__Host-sid=${sid}`, 'X-CSRF-Token': record?.csrfSecret ?? '' };
  };
  const cookiesOf = (response: request.Response): string[] =>
    (response.headers['set-cookie'] as unknown as string[] | undefined) ?? [];
  const claims = async (token: unknown) =>
    (await readInternalToken(String(token).replace('Bearer ', ''), internal.publicKey)).payload;

  const assertionReply = async (over: { sub?: string; amr?: string[] } = {}) => ({
    status: 200,
    body: {
      asercion: await signAssertion({
        key: assertionKeys.privateKey,
        iat: NOW_S,
        amr: ['pwd', 'face'],
        ...over,
      }),
    },
  });
  const loginSucceeds = async (over: { sub?: string; amr?: string[] } = {}) => {
    authSvc.on('POST /face/verify', await assertionReply(over));
    authSvc.on('GET /perfil', {
      status: 200,
      body: { usuario_id: USER_ID, nombre: 'Persona Ficticia', enrolamiento_requerido: false },
    });
  };
  const enrolled = { status: 201, body: { resultado: 'ENROLADO' } };

  describe('POST /bff/auth/face/verify', () => {
    it('[BIO-004] relays the capture and activates the session with amr pwd+face', async () => {
      await loginSucceeds();
      const { presid, cookie } = await pending();
      const frames = [frame(), frame()];

      const response = await send('/bff/auth/face/verify', capture(frames), { Cookie: cookie });

      expect(response.status).toBe(204);
      const [call] = authSvc.calls('POST /face/verify');
      const sent = await received(call);
      expect(sent.text).toEqual(expected);
      expect(sent.frames).toEqual(frames.map((bytes) => ({ type: 'image/jpeg', bytes })));
      expect(call.headers.cookie).toBeUndefined();
      expect(cookiesOf(response)).toContainEqual(
        expect.stringMatching(/^__Host-presid=; .*Max-Age=0$/),
      );
      const sid = /__Host-sid=([A-Za-z0-9_-]{43})/.exec(cookiesOf(response).join(';'))?.[1] ?? '';
      expect(await service.peek(sid)).toMatchObject({
        usuarioId: USER_ID,
        amr: ['pwd', 'face'],
        sesionRef: SESSION_REF,
      });
      expect(repository.presessions.has(sha256(presid))).toBe(false);
    });

    it('[BIO-004] sends a fresh token per audience, without amr', async () => {
      await loginSucceeds();
      const { cookie } = await pending();

      await send('/bff/auth/face/verify', capture(), { Cookie: cookie });

      const [call] = authSvc.calls('POST /face/verify');
      const auth = await claims(call.headers.authorization);
      const bio = await claims(call.headers['x-token-bio']);
      expect([auth.aud, bio.aud]).toEqual(['auth-svc', 'bio-svc']);
      expect([auth.sub, bio.sub]).toEqual([USER_ID, USER_ID]);
      expect([auth.amr, bio.amr]).toEqual([undefined, undefined]);
      expect(auth.jti).not.toBe(bio.jti);
    });

    it.each([
      ['an assertion for another user', { sub: OTHER_USER_ID }],
      ['an assertion that did not use the face', { amr: ['pwd', 'otp'] }],
    ])('[BIO-004] %s creates no session', async (_, over) => {
      await loginSucceeds(over);
      const { cookie } = await pending();

      const response = await send('/bff/auth/face/verify', capture(), { Cookie: cookie });

      expect(response.status).toBe(401);
      expect(response.body).toEqual({ error: 'verificacion_no_superada' });
      expect(cookiesOf(response)).toEqual([]);
    });

    // A matched face implies an enrolled one: a profile saying otherwise is inconsistent.
    it('[AUT-023] a face login whose profile still requires enrolment fails closed', async () => {
      await loginSucceeds();
      authSvc.on('GET /perfil', {
        status: 200,
        body: { usuario_id: USER_ID, nombre: 'Persona Ficticia', enrolamiento_requerido: true },
      });
      const { cookie } = await pending();

      const response = await send('/bff/auth/face/verify', capture(), { Cookie: cookie });

      expect(response.status).toBe(502);
      expect(cookiesOf(response)).toEqual([]);
      expect(repository.sessions.size).toBe(0);
    });

    it.each([
      [401, { error: 'verificacion_no_superada', siguiente_factor: 'TOTP' }],
      [403, { error: 'prohibido' }],
      [409, { error: 'reto_invalido' }],
      [429, { error: 'intente_mas_tarde' }],
    ])('bff-auth.yaml relays a %s from auth-svc without a session', async (status, body) => {
      const headers = status === 429 ? { 'Retry-After': '30' } : undefined;
      authSvc.on('POST /face/verify', { status, body, headers });
      const { cookie } = await pending();

      const response = await send('/bff/auth/face/verify', capture(), { Cookie: cookie });

      expect(response.status).toBe(status);
      expect(response.body).toEqual(body);
      expect(response.headers['retry-after']).toBe(headers?.['Retry-After']);
      expect(cookiesOf(response)).toEqual([]);
    });

    it('R14 anything outside the contract is a generic 502', async () => {
      authSvc.on('POST /face/verify', { status: 500, body: { error: 'traceback' } });
      const { cookie } = await pending();

      const response = await send('/bff/auth/face/verify', capture(), { Cookie: cookie });

      expect(response.status).toBe(502);
      expect(response.body).toEqual({ error: 'error_interno' });
    });

    it.each([
      ['no presession', 401, async () => ''],
      ['a presession waiting for TOTP', 403, async () => (await pending('TOTP')).cookie],
    ])('AUT-019 %s is %s and nothing is relayed', async (_, status, cookie) => {
      const response = await send('/bff/auth/face/verify', capture(), { Cookie: await cookie() });

      expect(response.status).toBe(status);
      expect(authSvc.requests).toEqual([]);
    });

    it.each([
      ['a body over 8 MB', 413, capture([frame(MAX_BYTES)])],
      ['more than 15 frames', 413, capture(Array.from({ length: 16 }, () => frame(8)))],
      ['no frames', 400, capture([])],
      ['no nonce', 400, multipart([fields[0], { name: 'frames', value: frame() }])],
      ['an extra field', 400, multipart([...fields, { name: 'x', value: '1' }])],
      // Only the bff says which session and which address this is.
      [
        'a sesion_ref from the browser',
        400,
        multipart([...fields, { name: 'sesion_ref', value: OTHER_USER_ID }]),
      ],
      ['an ip from the browser', 400, multipart([...fields, { name: 'ip', value: '10.0.0.1' }])],
      [
        'a repeated nonce',
        400,
        multipart([...fields, fields[1], { name: 'frames', value: frame() }]),
      ],
      [
        'a frame that is not image/jpeg',
        400,
        multipart([...fields, { name: 'frames', value: frame(), type: 'image/png' }]),
      ],
      ['a truncated body', 400, capture().subarray(0, 60)],
    ])('R6 rejects %s with %s before calling auth-svc', async (_, status, body) => {
      const { cookie } = await pending();

      const response = await send('/bff/auth/face/verify', body, { Cookie: cookie });

      expect(response.status).toBe(status);
      expect(authSvc.requests).toEqual([]);
    });
  });

  describe('R6: the number of parts is bounded before the body is parsed', () => {
    afterEach(() => jest.restoreAllMocks());

    /** Thousands of near-empty parts, well under the byte limit. */
    const tiny = (name: string): Buffer =>
      multipart([...fields, ...Array.from({ length: 5000 }, () => ({ name, value: 'x' }))]);
    const verify = async (body: Buffer, contentType = CONTENT_TYPE) => {
      const { cookie } = await pending();
      return send('/bff/auth/face/verify', body, { Cookie: cookie, 'Content-Type': contentType });
    };

    it.each([
      ['tiny frames', tiny('frames')],
      ['tiny unknown fields', tiny('x')],
      ['16 frames', capture(Array.from({ length: 16 }, () => frame(8)))],
    ])('answers 413 to %s without parsing them', async (_, body) => {
      const parse = jest.spyOn(Response.prototype, 'formData');

      const response = await verify(body);

      expect(body.length).toBeLessThan(MAX_BYTES);
      expect(response.status).toBe(413);
      expect(parse).not.toHaveBeenCalled();
      expect(authSvc.requests).toEqual([]);
    });

    it('accepts exactly 15 frames', async () => {
      await loginSucceeds();

      const response = await verify(capture(Array.from({ length: 15 }, () => frame(8))));

      expect(response.status).toBe(204);
    });

    it('accepts a quoted boundary', async () => {
      await loginSucceeds();

      const response = await verify(capture(), `multipart/form-data; boundary="${BOUNDARY}"`);

      expect(response.status).toBe(204);
    });

    // The count and the parser must never disagree on what the delimiter is.
    it.each([
      ['no boundary', 'multipart/form-data'],
      ['two boundaries', `${CONTENT_TYPE}; boundary=other`],
      ['another parameter first', `multipart/form-data; x="; boundary=other"; boundary=a`],
    ])('answers 400 to a Content-Type with %s', async (_, contentType) => {
      const parse = jest.spyOn(Response.prototype, 'formData');

      const response = await verify(capture(), contentType);

      expect(response.status).toBe(400);
      expect(parse).not.toHaveBeenCalled();
    });
  });

  describe('R8: without the right cookie the capture is never read', () => {
    /**
     * Announces a 5 MB body and sends none of it. An answer proves the bff decided on the
     * headers alone; one that waits for the body to buffer it never answers.
     */
    const withheld = async (path: string, headers: Record<string, string>) => {
      await app.listen(0, '127.0.0.1');
      const { port } = app.getHttpServer().address() as AddressInfo;
      return new Promise<{ status: number; body: unknown }>((resolve, reject) => {
        const req = httpRequest({
          host: '127.0.0.1',
          port,
          path,
          method: 'POST',
          headers: {
            Origin: ORIGIN,
            'Content-Type': CONTENT_TYPE,
            'Content-Length': '5000000',
            ...headers,
          },
        });
        const giveUp = setTimeout(() => {
          req.destroy();
          reject(new Error('no answer: the bff is waiting for the body'));
        }, 1000);
        req.on('response', (res) => {
          const chunks: Buffer[] = [];
          res.on('data', (chunk: Buffer) => chunks.push(chunk));
          res.on('end', () => {
            clearTimeout(giveUp);
            req.destroy();
            resolve({
              status: res.statusCode ?? 0,
              body: JSON.parse(Buffer.concat(chunks).toString('utf8')) as unknown,
            });
          });
        });
        req.on('error', reject);
        req.flushHeaders();
      });
    };
    const noPresession = { error: 'verificacion_no_superada' };

    it.each([
      ['no cookie', 401, noPresession, async () => ''],
      ['an unknown presession', 401, noPresession, async () => '__Host-presid=unknown'],
      [
        'a presession waiting for TOTP',
        403,
        { error: 'prohibido' },
        async () => (await pending('TOTP')).cookie,
      ],
    ])('verify with %s answers %s', async (_, status, body, cookie) => {
      const response = await withheld('/bff/auth/face/verify', { Cookie: await cookie() });

      expect(response).toEqual({ status, body });
      expect(authSvc.requests).toEqual([]);
    });

    it('enroll without a session answers 401', async () => {
      const response = await withheld('/bff/auth/face/enroll', {});

      expect(response).toEqual({ status: 401, body: { error: 'no_autenticado' } });
    });

    it('R14 a session store failure is a generic 500, still without reading', async () => {
      jest.spyOn(repository, 'findPresession').mockRejectedValueOnce(new Error('redis down'));

      const response = await withheld('/bff/auth/face/verify', { Cookie: '__Host-presid=any' });

      expect(response).toEqual({ status: 500, body: { error: 'error_interno' } });
      expect(lines.join('\n')).not.toContain('redis down');
    });
  });

  describe('POST /bff/auth/face/enroll', () => {
    it('[BIO-012] relays the capture of a session with amr pwd+otp', async () => {
      authSvc.on('POST /face/enroll', enrolled);
      const headers = await active();
      const frames = [frame()];

      const response = await send('/bff/auth/face/enroll', capture(frames), headers);

      expect(response.status).toBe(201);
      expect(response.body).toEqual({ resultado: 'ENROLADO' });
      const [call] = authSvc.calls('POST /face/enroll');
      const sent = await received(call);
      expect(sent.text).toEqual(expected);
      expect(sent.frames).toEqual(frames.map((bytes) => ({ type: 'image/jpeg', bytes })));
      expect(call.headers.cookie).toBeUndefined();
      expect(call.headers['x-csrf-token']).toBeUndefined();
      const auth = await claims(call.headers.authorization);
      const bio = await claims(call.headers['x-token-bio']);
      expect([auth.aud, bio.aud]).toEqual(['auth-svc', 'bio-svc']);
      expect([auth.amr, bio.amr]).toEqual([
        ['pwd', 'otp'],
        ['pwd', 'otp'],
      ]);
    });

    it.each([
      ['no cookie', 401, async () => ({})],
      ['only a presession', 401, async () => ({ Cookie: (await pending()).cookie })],
      ['a session with amr pwd+face', 403, async () => active(['pwd', 'face'])],
    ])('[BIO-012] %s is %s and nothing is relayed', async (_, status, headers) => {
      const response = await send('/bff/auth/face/enroll', capture(), await headers());

      expect(response.status).toBe(status);
      expect(authSvc.requests).toEqual([]);
    });

    it.each([
      [403, { error: 'prohibido' }],
      [409, { error: 'reto_invalido' }],
      [422, { error: 'enrolamiento_no_superado' }],
    ])('bff-auth.yaml relays a %s and leaves the session alone', async (status, body) => {
      authSvc.on('POST /face/enroll', { status, body });

      const response = await send('/bff/auth/face/enroll', capture(), await active());

      expect(response.status).toBe(status);
      expect(response.body).toEqual(body);
      expect(cookiesOf(response)).toEqual([]);
    });
  });

  describe('POST /bff/auth/face/enroll from PENDIENTE_ENROLAMIENTO', () => {
    const enrolling = async () => {
      const { presid } = await pending('TOTP');
      const estado = 'PENDIENTE_ENROLAMIENTO' as const;
      const sid = (await service.activate(presid, { ...identity, estado })) ?? '';
      const csrf = (await service.peek(sid))?.csrfSecret ?? '';
      return { sid, csrf, headers: { Cookie: `__Host-sid=${sid}`, 'X-CSRF-Token': csrf } };
    };
    const session = (cookie: string) =>
      request(app.getHttpServer()).get('/bff/session').set('Cookie', cookie);

    it('[SES-018] a successful enrolment activates the session under a new sid and CSRF secret', async () => {
      authSvc.on('POST /face/enroll', enrolled);
      const before = await enrolling();

      const response = await send('/bff/auth/face/enroll', capture(), before.headers);

      expect(response.status).toBe(201);
      const [cookie] = cookiesOf(response);
      expect(cookie).toMatch(/^__Host-sid=[\w-]{43}; HttpOnly; Secure; SameSite=Strict; Path=\/$/);
      const newCookie = cookie.split(';')[0];
      expect(newCookie).not.toBe(before.headers.Cookie);
      expect((await session(before.headers.Cookie)).status).toBe(401);
      const after = await session(newCookie);
      expect(after.body).toMatchObject({ estado: 'ACTIVA' });
      expect(after.body.csrfToken).not.toBe(before.csrf);
      expect(after.body.expiraAbsolutaEn).toBe(new Date(NOW + 8 * 3600 * 1000).toISOString());
    });

    it.each([409, 422])('[SES-019] a %s leaves the session pending', async (status) => {
      authSvc.on('POST /face/enroll', { status, body: {} });
      const before = await enrolling();

      const response = await send('/bff/auth/face/enroll', capture(), before.headers);

      expect(response.status).toBe(status);
      expect(cookiesOf(response)).toEqual([]);
      expect((await session(before.headers.Cookie)).body).toMatchObject({
        estado: 'PENDIENTE_ENROLAMIENTO',
      });
    });

    it('[SES-018] a session revoked while enrolling is not brought back', async () => {
      authSvc.on('POST /face/enroll', enrolled);
      const before = await enrolling();
      jest.spyOn(repository, 'rotate').mockImplementationOnce(async () => {
        await repository.revokeUser(USER_ID);
        return false;
      });

      const response = await send('/bff/auth/face/enroll', capture(), before.headers);

      expect(response.status).toBe(401);
      expect(response.body).toEqual({ error: 'no_autenticado' });
      expect(cookiesOf(response).join()).toContain('__Host-sid=; ');
      expect(repository.sessions.size).toBe(0);
    });

    it('[SES-018] re-enrolling from an active session keeps its sid', async () => {
      authSvc.on('POST /face/enroll', enrolled);

      const response = await send('/bff/auth/face/enroll', capture(), await active());

      expect(response.status).toBe(201);
      expect(cookiesOf(response)).toEqual([]);
    });
  });

  describe('R8, R11: memory only, nothing sensitive in logs', () => {
    afterEach(() => jest.restoreAllMocks());

    it('[BIO-007] relays a 5 MB capture without writing any file', async () => {
      authSvc.on('POST /face/enroll', enrolled);
      const headers = await active();
      const writes = [
        jest.spyOn(fs, 'createWriteStream'),
        jest.spyOn(fs, 'writeFile'),
        jest.spyOn(fs, 'writeFileSync'),
        jest.spyOn(fs, 'appendFile'),
        jest.spyOn(fs.promises, 'writeFile'),
        jest.spyOn(fs.promises, 'open'),
      ];

      const response = await send('/bff/auth/face/enroll', capture([frame(5_000_000)]), headers);

      expect(response.status).toBe(201);
      for (const write of writes) {
        expect(write).not.toHaveBeenCalled();
      }
    });

    const ANY_UUID = '[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}';

    it.each([
      ['the UUID received', { 'X-Request-Id': REQ_ID }, REQ_ID],
      ['a generated one', {} as Record<string, string>, ANY_UUID],
      ['a new one for an id that is not a UUID', { 'X-Request-Id': 'req-abc.123' }, ANY_UUID],
    ])('R11 auth-svc gets the logged correlation_id: %s', async (_, extra, id) => {
      authSvc.on('POST /face/enroll', enrolled);
      const headers = await active();

      await send('/bff/auth/face/enroll', capture(), { ...headers, ...extra });

      const [call] = authSvc.calls('POST /face/enroll');
      const logged = JSON.parse(lines.at(-1) ?? '{}') as { correlation_id: string };
      expect(call.headers['x-request-id']).toBe(logged.correlation_id);
      expect(logged.correlation_id).toMatch(new RegExp(`^${id}$`));
    });

    it('R11 logs carry no frame, nonce, token or cookie', async () => {
      authSvc.on('POST /face/enroll', { status: 500 });
      const headers = await active();

      const response = await send('/bff/auth/face/enroll', capture(), headers);

      expect(response.status).toBe(502);
      const all = lines.join('\n');
      const secrets = [MARKER, NONCE, SESSION_REF, 'eyJ', headers.Cookie, headers['X-CSRF-Token']];
      for (const secret of secrets) {
        expect(all).not.toContain(secret);
      }
    });
  });

  describe('[BIO-008] images do not travel through GraphQL', () => {
    const operation = (image: Buffer): string =>
      JSON.stringify({
        query: 'query($q: String) { usuarios(busqueda: $q) { total } }',
        variables: { q: image.toString('base64') },
      });

    it.each([
      ['multipart', 403, CONTENT_TYPE, capture()],
      ['a large JSON variable', 413, 'application/json', Buffer.from(operation(frame(200_000)))],
    ])('rejects an image as %s with %s and relays nothing', async (_, status, type, body) => {
      const response = await send('/graphql/admin', body, {
        ...(await active()),
        'Content-Type': type,
        'X-Request-Id': randomUUID(),
      });

      expect(response.status).toBe(status);
      expect(authSvc.requests).toEqual([]);
    });
  });
});
