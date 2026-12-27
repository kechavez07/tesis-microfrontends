import type { NestExpressApplication } from '@nestjs/platform-express';
import { createLocalJWKSet, jwtVerify, type JSONWebKeySet } from 'jose';
import request from 'supertest';
import { createApp } from '../../src/app';
import { InternalTokenIssuer } from '../../src/tokens/internal-token.issuer';
import { FakeAuthSvc } from '../support/fake-auth-svc';
import { InMemorySessionRepository } from '../support/in-memory-session.repository';
import { InMemoryReplayStore, newKeyPair } from '../support/tokens';

const ORIGIN = 'https://plataforma.example';
const PATH = '/internal/jwks.json';
const CONSUMER = {
  algorithms: ['ES256'],
  typ: 'at+jwt',
  issuer: 'https://bff.internal',
  audience: 'auth-svc',
};

describe('GET /internal/jwks.json (contracts/token-interno, JWKS)', () => {
  const internal = newKeyPair();
  const authSvc = new FakeAuthSvc();
  let app: NestExpressApplication;

  beforeAll(async () => {
    await authSvc.start();
    app = await createApp({
      redis: { ping: async () => 'PONG' },
      sessions: new InMemorySessionRepository(Date.now),
      appOrigin: ORIGIN,
      writeLog: () => undefined,
      login: {
        authSvcUrl: authSvc.url,
        internalSigningKey: internal.privateKey,
        assertionPublicKey: newKeyPair().publicKey,
        assertionReplay: new InMemoryReplayStore(),
        trustedProxies: [],
      },
    });
  });
  afterAll(async () => {
    await app.close();
    await authSvc.stop();
  });

  const http = () => request(app.getHttpServer());
  const publishedKeys = async (): Promise<JSONWebKeySet> => (await http().get(PATH)).body;

  it('[TOK-006] publishes exactly the public parameters of the signing key and its kid', async () => {
    const response = await http().get(PATH);

    expect(response.status).toBe(200);
    const { x, y } = internal.publicKey.export({ format: 'jwk' });
    expect(response.body).toEqual({
      keys: [{ kty: 'EC', crv: 'P-256', kid: expect.any(String), x, y }],
    });
  });

  it('[TOK-006] never publishes the private parameter d', async () => {
    const response = await http().get(PATH);

    expect(response.status).toBe(200);
    expect(response.body.keys[0]).not.toHaveProperty('d');
    expect(response.text).not.toContain(internal.privateKey.export({ format: 'jwk' }).d);
  });

  it('[TOK-001] a consumer holding only the JWKS verifies the token the bff sends to auth-svc', async () => {
    authSvc.on('POST /password', { status: 401, body: { error: 'credenciales_invalidas' } });
    await http()
      .post('/bff/auth/password')
      .set({ Origin: ORIGIN, 'Content-Type': 'application/json' })
      .send({ email: 'persona@universidad.example', password: 'clave-ficticia-123' });
    const [call] = authSvc.calls('POST /password');
    const token = String(call.headers.authorization).replace('Bearer ', '');
    const jwks = await publishedKeys();

    const { protectedHeader, payload } = await jwtVerify(token, createLocalJWKSet(jwks), CONSUMER);

    expect(protectedHeader.kid).toBe(jwks.keys[0].kid);
    expect(payload.sub).toBe('bff');
  });

  it('[TOK-006] the JWKS does not verify a token signed with another key', async () => {
    const foreign = await new InternalTokenIssuer(newKeyPair().privateKey).issue(
      'SIN_USUARIO',
      'auth-svc',
      { sub: 'bff', roles: [] },
    );

    await expect(
      jwtVerify(foreign, createLocalJWKSet(await publishedKeys()), CONSUMER),
    ).rejects.toThrow('no applicable key');
  });

  it.each(['/bff/internal/jwks.json', '/bff/jwks.json', '/INTERNAL/jwks.json'])(
    'JWKS is not served at %s',
    async (path) => {
      expect((await http().get(path)).status).toBe(404);
    },
  );
});
