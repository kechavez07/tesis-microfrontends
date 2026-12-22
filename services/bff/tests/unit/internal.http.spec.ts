import { randomUUID } from 'node:crypto';
import type { NestExpressApplication } from '@nestjs/platform-express';
import { SignJWT } from 'jose';
import request from 'supertest';
import { createApp } from '../../src/app';
import { SessionService, hashOf, type Identity } from '../../src/session/session.service';
import { InternalTokenIssuer, type Audience } from '../../src/tokens/internal-token.issuer';
import { identity, OTHER_USER_ID, presession, USER_ID } from '../support/identities';
import { InMemorySessionRepository } from '../support/in-memory-session.repository';
import { InMemoryReplayStore, newKeyPair, readInternalToken } from '../support/tokens';

const NOW = Date.parse('2026-12-10T12:00:00.000Z');
const ADMIN_ID = '99999999-9999-4999-8999-999999999999';
const REQ_ID = '55555555-5555-4555-8555-555555555555';
const EXCHANGE = '/internal/token/intercambio';
const REVOKE = '/internal/sesiones/revocacion';
const ADMIN: Partial<Identity> = { usuarioId: ADMIN_ID, roles: ['ADMIN'] };

class RedisDown extends InMemorySessionRepository {
  async find(): Promise<never> {
    throw new Error('ECONNREFUSED');
  }
  async revokeUser(): Promise<never> {
    throw new Error('ECONNREFUSED');
  }
}

describe('internal endpoints for admin-svc (contracts/openapi/bff-interno.yaml)', () => {
  const internal = newKeyPair();
  let app: NestExpressApplication;
  let repository: InMemorySessionRepository;
  let sessions: SessionService;
  let lines: string[];

  const start = async (repo: InMemorySessionRepository): Promise<void> => {
    app = await createApp({
      redis: { ping: async () => 'PONG' },
      sessions: repo,
      now: () => NOW,
      appOrigin: 'https://plataforma.example',
      writeLog: (line) => lines.push(line),
      login: {
        authSvcUrl: 'http://auth-svc.invalid',
        internalSigningKey: internal.privateKey,
        assertionPublicKey: newKeyPair().publicKey,
        assertionReplay: new InMemoryReplayStore(),
        trustedProxies: [],
      },
    });
  };

  beforeEach(async () => {
    lines = [];
    repository = new InMemorySessionRepository(() => NOW);
    sessions = new SessionService(repository, () => NOW);
    await start(repository);
  });
  afterEach(() => app.close());

  const signIn = async (over: Partial<Identity> = {}): Promise<string> => {
    const presid = await sessions.createPresession({
      ...presession,
      usuarioRef: over.usuarioId ?? USER_ID,
    });
    return (await sessions.activate(presid, { ...identity, ...over })) ?? 'no-session-id';
  };

  const issueAt = (
    nowMs: number,
    aud: Audience,
    claims: Parameters<InternalTokenIssuer['issue']>[2],
  ) => new InternalTokenIssuer(internal.privateKey, () => nowMs).issue('ACTIVA', aud, claims);

  /** A token as the bff would forward it to admin-svc. */
  const adminToken = async (
    sid: string,
    over: { nowMs?: number; roles?: Identity['roles']; aud?: Audience } = {},
  ) =>
    issueAt(over.nowMs ?? NOW, over.aud ?? 'admin-svc', {
      sub: ADMIN_ID,
      roles: over.roles ?? ['ADMIN'],
      amr: ['pwd', 'otp'],
      sid: hashOf(sid),
    });

  const call = (path: string, token: string | undefined, body: unknown) => {
    const req = request(app.getHttpServer())
      .post(path)
      .set({ 'Content-Type': 'application/json', 'X-Request-Id': REQ_ID });
    return (token ? req.set('Authorization', `Bearer ${token}`) : req).send(body as object);
  };

  const exchange = (token: string | undefined, aud: unknown = 'auth-svc') =>
    call(EXCHANGE, token, { aud });

  describe(EXCHANGE, () => {
    it('[TOK-019] signs an auth-svc token that keeps sub, roles, amr and sid and adds act', async () => {
      const sid = await signIn(ADMIN);
      const received = await adminToken(sid);

      const response = await exchange(received);

      expect(response.status).toBe(200);
      expect(response.headers['cache-control']).toBe('no-store');
      expect(Object.keys(response.body)).toEqual(['token']);
      const { payload, protectedHeader } = await readInternalToken(
        response.body.token,
        internal.publicKey,
      );
      const before = (await readInternalToken(received, internal.publicKey)).payload;
      expect(protectedHeader.typ).toBe('at+jwt');
      expect(payload).toMatchObject({
        aud: 'auth-svc',
        sub: ADMIN_ID,
        roles: ['ADMIN'],
        amr: ['pwd', 'otp'],
        sid: hashOf(sid),
        act: { sub: 'admin-svc' },
        iat: NOW / 1000,
      });
      expect(payload.jti).not.toBe(before.jti);
      expect(payload.exp).toBeLessThanOrEqual(before.exp as number);
      expect(payload.exp).toBeLessThanOrEqual(NOW / 1000 + 300);
    });

    it('[TOK-019] never outlives the received token', async () => {
      const sid = await signIn(ADMIN);
      const received = await adminToken(sid, { nowMs: NOW - 100_000 });

      const response = await exchange(received);

      expect(response.status).toBe(200);
      const { payload } = await readInternalToken(response.body.token, internal.publicKey);
      expect(payload.exp).toBe(NOW / 1000 + 200);
    });

    it.each(['bio-svc', 'academico-svc', 'biblioteca-svc', 'admin-svc', 'otro'])(
      '[TOK-019] asking for aud=%s answers 403 without signing',
      async (aud) => {
        const sid = await signIn(ADMIN);

        const response = await exchange(await adminToken(sid), aud);

        expect(response.status).toBe(403);
        expect(response.body).toEqual({ error: 'prohibido' });
        expect(response.text).not.toContain('token');
      },
    );

    it('[TOK-019] a token without ADMIN answers 403 without signing', async () => {
      const sid = await signIn({ ...ADMIN, roles: ['DOCENTE'] });

      const response = await exchange(await adminToken(sid, { roles: ['DOCENTE'] }));

      expect(response.status).toBe(403);
      expect(response.body).toEqual({ error: 'prohibido' });
    });

    it('[TOK-019] a sid with no session answers 403', async () => {
      const response = await exchange(await adminToken('sid-que-no-existe'));

      expect(response.status).toBe(403);
    });

    it('[TOK-019] a revoked session answers 403', async () => {
      const sid = await signIn(ADMIN);
      const token = await adminToken(sid);
      await sessions.revoke(sid);

      expect((await exchange(token)).status).toBe(403);
    });

    it('[TOK-019] a token without sid answers 403', async () => {
      const token = await issueAt(NOW, 'admin-svc', { sub: ADMIN_ID, roles: ['ADMIN'] });

      expect((await exchange(token)).status).toBe(403);
    });

    it('[TOK-019] a sid that belongs to another user answers 403', async () => {
      const sid = await signIn({ ...ADMIN, usuarioId: OTHER_USER_ID });

      expect((await exchange(await adminToken(sid))).status).toBe(403);
    });

    it('[TOK-019] a token for another aud answers 401', async () => {
      const sid = await signIn(ADMIN);

      const response = await exchange(await adminToken(sid, { aud: 'academico-svc' }));

      expect(response.status).toBe(401);
      expect(response.body).toEqual({ error: 'no_autenticado' });
    });

    it('[TOK-019] an expired token answers 401', async () => {
      const sid = await signIn(ADMIN);

      expect((await exchange(await adminToken(sid, { nowMs: NOW - 340_000 }))).status).toBe(401);
    });

    it('[TOK-019] an HS256 token answers 401', async () => {
      const sid = await signIn(ADMIN);
      const forged = await new SignJWT({ roles: ['ADMIN'], sid: hashOf(sid) })
        .setProtectedHeader({ alg: 'HS256', typ: 'at+jwt' })
        .setIssuer('https://bff.internal')
        .setSubject(ADMIN_ID)
        .setAudience('admin-svc')
        .setIssuedAt(NOW / 1000)
        .setExpirationTime(NOW / 1000 + 300)
        .setJti(randomUUID())
        .sign(new TextEncoder().encode('clave-ficticia-de-prueba-0123456789'));

      expect((await exchange(forged)).status).toBe(401);
    });

    it('[TOK-019] a token signed with another key, or none, answers 401', async () => {
      const sid = await signIn(ADMIN);
      const foreign = await new InternalTokenIssuer(newKeyPair().privateKey, () => NOW).issue(
        'ACTIVA',
        'admin-svc',
        {
          sub: ADMIN_ID,
          roles: ['ADMIN'],
          sid: hashOf(sid),
        },
      );

      expect((await exchange(foreign)).status).toBe(401);
      expect((await exchange(undefined)).status).toBe(401);
    });

    it('[TOK-019] a body that is not {aud} answers 400 without signing', async () => {
      const sid = await signIn(ADMIN);
      const token = await adminToken(sid);

      expect((await call(EXCHANGE, token, {})).status).toBe(400);
      expect((await call(EXCHANGE, token, { aud: 'auth-svc', extra: 1 })).status).toBe(400);
    });

    it('[TOK-019] session store down answers 503 without signing', async () => {
      const down = new RedisDown(() => NOW);
      await app.close();
      await start(down);
      const token = await adminToken('cualquiera');

      const response = await exchange(token);

      expect(response.status).toBe(503);
      expect(response.body).toEqual({ error: 'servicio_no_disponible' });
    });

    it('[TOK-019] does not log the token', async () => {
      const sid = await signIn(ADMIN);
      const token = await adminToken(sid);

      await exchange(token);

      expect(lines.join('\n')).not.toContain(token);
      expect(lines.join('\n')).toContain(REQ_ID);
    });
  });

  describe(REVOKE, () => {
    it('[TOK-021] deletes every session of the user, twice, and leaves the rest', async () => {
      const adminSid = await signIn(ADMIN);
      const u1 = await signIn();
      const u2 = await signIn();
      const v = await signIn({ usuarioId: OTHER_USER_ID });
      const token = await adminToken(adminSid);

      const first = await call(REVOKE, token, { usuario_id: USER_ID });
      const second = await call(REVOKE, token, { usuario_id: USER_ID });

      expect([first.status, second.status]).toEqual([204, 204]);
      expect(await sessions.peek(u1)).toBeNull();
      expect(await sessions.peek(u2)).toBeNull();
      expect(await sessions.peek(v)).not.toBeNull();
      expect(await sessions.peek(adminSid)).not.toBeNull();
    });

    it('[TOK-021] a token without ADMIN answers 403 and deletes nothing', async () => {
      const sid = await signIn({ ...ADMIN, roles: ['DOCENTE'] });
      const victim = await signIn();

      const response = await call(REVOKE, await adminToken(sid, { roles: ['DOCENTE'] }), {
        usuario_id: USER_ID,
      });

      expect(response.status).toBe(403);
      expect(await sessions.peek(victim)).not.toBeNull();
    });

    it('[TOK-021] a revoked administrator session answers 403 and deletes nothing', async () => {
      const sid = await signIn(ADMIN);
      const victim = await signIn();
      const token = await adminToken(sid);
      await sessions.revoke(sid);

      expect((await call(REVOKE, token, { usuario_id: USER_ID })).status).toBe(403);
      expect(await sessions.peek(victim)).not.toBeNull();
    });

    it('[TOK-021] a token for another aud answers 401 and deletes nothing', async () => {
      const sid = await signIn(ADMIN);
      const victim = await signIn();

      const response = await call(REVOKE, await adminToken(sid, { aud: 'auth-svc' }), {
        usuario_id: USER_ID,
      });

      expect(response.status).toBe(401);
      expect(await sessions.peek(victim)).not.toBeNull();
    });

    it('[TOK-021] an invalid usuario_id answers 400', async () => {
      const token = await adminToken(await signIn(ADMIN));

      expect((await call(REVOKE, token, { usuario_id: 'no-es-uuid' })).status).toBe(400);
      expect((await call(REVOKE, token, {})).status).toBe(400);
    });

    it('[TOK-021] session store down answers 503', async () => {
      const sid = await signIn(ADMIN);
      const token = await adminToken(sid);
      const down = new RedisDown(() => NOW);
      down.sessions.set(hashOf(sid), repository.sessions.get(hashOf(sid))!);
      await app.close();
      await start(down);

      // `find` also fails: the store is unreachable before and during the deletion.
      const response = await call(REVOKE, token, { usuario_id: USER_ID });

      expect(response.status).toBe(503);
      expect(response.body).toEqual({ error: 'servicio_no_disponible' });
    });
  });
});
