import { randomUUID } from 'node:crypto';
import { exportSPKI, generateKeyPair, type JWTPayload, SignJWT, UnsecuredJWT } from 'jose';
import { ADMIN_ID, KID, type Platform, REQUEST_ID, startPlatform } from '../support/platform';

// contracts/token-interno/contrato.md, "Validación obligatoria en cada consumidor".
// The tenth case, another user's resource (IDOR), does not apply: ADMIN manages every user.
const LIST = '{ usuarios { total } }';

describe('internal token validation (R4)', () => {
  let platform: Platform;

  beforeEach(async () => {
    platform = await startPlatform();
  });

  afterEach(async () => {
    await platform.close();
  });

  const now = () => Math.floor(Date.now() / 1000);

  /** A valid admin token, except for what each case changes. `undefined` removes a claim. */
  const claims = (change: JWTPayload = {}): JWTPayload => ({
    iss: 'https://bff.internal',
    sub: ADMIN_ID,
    aud: 'admin-svc',
    roles: ['ADMIN'],
    amr: ['pwd', 'face'],
    sid: 'session-hash',
    iat: now(),
    exp: now() + 300,
    jti: randomUUID(),
    ...change,
  });

  const sign = (change: JWTPayload = {}, header: { typ?: string; kid?: string } = {}) =>
    new SignJWT(claims(change))
      .setProtectedHeader({ alg: 'ES256', typ: 'at+jwt', kid: KID, ...header })
      .sign(platform.keys.privateKey);

  const cases: [string, () => Promise<string> | string][] = [
    ['[TOK-003] aud of another service', () => sign({ aud: 'academico-svc' })],
    ['[TOK-003] aud as a list', () => sign({ aud: ['admin-svc', 'auth-svc'] })],
    ['[TOK-004] alg=none', () => new UnsecuredJWT(claims()).encode()],
    [
      '[TOK-004] HS256 signed with the public key',
      async () =>
        new SignJWT(claims())
          .setProtectedHeader({ alg: 'HS256', typ: 'at+jwt', kid: KID })
          .sign(new TextEncoder().encode(await exportSPKI(platform.keys.publicKey))),
    ],
    [
      '[TOK-005] an exp older than the 30 s tolerance',
      () => sign({ iat: now() - 340, exp: now() - 40 }),
    ],
    ['[TOK-002] a lifetime over 300 s', () => sign({ exp: now() + 301 })],
    ['[TOK-002] no exp', () => sign({ exp: undefined })],
    ['[TOK-002] no iat', () => sign({ iat: undefined })],
    ['[TOK-016] sub=bff', () => sign({ sub: 'bff' })],
    ['R4 no sub', () => sign({ sub: undefined })],
    ['R4 another typ', () => sign({}, { typ: 'JWT' })],
    ['R4 another issuer', () => sign({ iss: 'https://otro.internal' })],
    [
      '[TOK-006] a signature from an unknown kid',
      async () => {
        const other = await generateKeyPair('ES256');
        return new SignJWT(claims())
          .setProtectedHeader({ alg: 'ES256', typ: 'at+jwt', kid: 'other-key' })
          .sign(other.privateKey);
      },
    ],
  ];

  it.each(cases)('%s is answered 401 without detail', async (_case, build) => {
    const token = await build();

    const response = await platform.graphql(token, LIST);

    expect(response.status).toBe(401);
    expect(response.body).toEqual({ error: 'no_autorizado' });
    expect(platform.auth.calls).toEqual([]);
    expect(platform.bff.calls.filter((call) => call.path !== '/internal/jwks.json')).toEqual([]);
  });

  it('R4 accepts a token that meets every rule', async () => {
    const response = await platform.graphql(await sign(), LIST);

    expect(response.status).toBe(200);
    expect(response.body).toEqual({ data: { usuarios: { total: 1 } } });
  });

  it('[TOK-006] downloads the JWKS once for an unknown kid', async () => {
    await platform.graphql(await sign({}, { kid: 'other-key' }), LIST);

    const downloads = platform.bff.calls.filter((call) => call.path === '/internal/jwks.json');
    expect(downloads).toHaveLength(1);
  });

  it('[TOK-007] ignores identity headers without a valid token', async () => {
    const response = await platform
      .graphql(undefined, LIST)
      .set('X-User-Id', ADMIN_ID)
      .set('X-Roles', 'ADMIN');

    expect(response.status).toBe(401);
    expect(platform.auth.calls).toEqual([]);
  });

  it('R11 records the rejection with the correlation_id and without the token', async () => {
    const token = await sign({ aud: 'academico-svc' });

    await platform.graphql(token, LIST);

    const entries = platform.lines.map((line) => JSON.parse(line) as Record<string, unknown>);
    expect(entries).toContainEqual(
      expect.objectContaining({
        level: 'warn',
        event: 'internal_token_rejected',
        correlation_id: REQUEST_ID,
      }),
    );
    expect(platform.lines.join('\n')).not.toContain(token);
  });
});
