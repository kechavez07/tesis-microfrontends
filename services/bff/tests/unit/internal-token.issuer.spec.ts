import { calculateJwkThumbprint } from 'jose';
import { InternalTokenIssuer, type IssuerState } from '../../src/tokens/internal-token.issuer';
import { newKeyPair, readInternalToken } from '../support/tokens';

const NOW = Date.parse('2026-12-08T12:00:00.000Z');
const USER = '11111111-1111-4111-8111-111111111111';
const AUDIENCES = ['auth-svc', 'bio-svc', 'admin-svc', 'academico-svc', 'biblioteca-svc'] as const;
const DOMAIN = ['admin-svc', 'academico-svc', 'biblioteca-svc'] as const;

describe('internal token issuer (contracts/token-interno)', () => {
  const keys = newKeyPair();
  const issuer = new InternalTokenIssuer(keys.privateKey, () => NOW);
  const claims = { sub: USER, roles: ['ESTUDIANTE' as const], amr: ['pwd', 'otp'] };

  it.each(AUDIENCES)(
    '[TOK-001] signs a token whose only audience is %s when the session is ACTIVA',
    async (aud) => {
      const token = await issuer.issue('ACTIVA', aud, claims);

      const { payload, protectedHeader } = await readInternalToken(token, keys.publicKey);
      expect(protectedHeader).toMatchObject({ alg: 'ES256', typ: 'at+jwt' });
      expect(payload).toMatchObject({
        iss: 'https://bff.internal',
        aud,
        sub: USER,
        roles: ['ESTUDIANTE'],
        amr: ['pwd', 'otp'],
      });
      expect(typeof aud).toBe('string');
      expect(payload.jti).toMatch(/^[0-9a-f-]{36}$/);
    },
  );

  it('[TOK-001] header is exactly alg, typ and the kid of the signing key (RFC 7638)', async () => {
    const token = await issuer.issue('ACTIVA', 'auth-svc', claims);

    const { protectedHeader } = await readInternalToken(token, keys.publicKey);
    expect(protectedHeader).toEqual({
      alg: 'ES256',
      typ: 'at+jwt',
      kid: await calculateJwkThumbprint(keys.publicKey.export({ format: 'jwk' })),
    });
  });

  it('[TOK-006] a different signing key gets a different kid', async () => {
    const other = newKeyPair();
    const mine = await readInternalToken(
      await issuer.issue('ACTIVA', 'auth-svc', claims),
      keys.publicKey,
    );
    const theirs = await readInternalToken(
      await new InternalTokenIssuer(other.privateKey, () => NOW).issue(
        'ACTIVA',
        'auth-svc',
        claims,
      ),
      other.publicKey,
    );

    expect(theirs.protectedHeader.kid).toEqual(expect.any(String));
    expect(theirs.protectedHeader.kid).not.toBe(mine.protectedHeader.kid);
  });

  it('[TOK-002] lives at most 300 s and is a new token on every call', async () => {
    const first = await readInternalToken(
      await issuer.issue('ACTIVA', 'auth-svc', claims),
      keys.publicKey,
    );
    const second = await readInternalToken(
      await issuer.issue('ACTIVA', 'auth-svc', claims),
      keys.publicKey,
    );

    expect((first.payload.exp ?? 0) - (first.payload.iat ?? 0)).toBeLessThanOrEqual(300);
    expect(first.payload.iat).toBe(NOW / 1000);
    expect(first.payload.jti).not.toBe(second.payload.jti);
  });

  it('issuer rule (token-interno, TOK-017 pending in its change): omits amr when none is given (login and presession calls)', async () => {
    const token = await issuer.issue('PENDIENTE_TOTP', 'auth-svc', { sub: USER, roles: [] });

    expect((await readInternalToken(token, keys.publicKey)).payload).not.toHaveProperty('amr');
  });

  const allowed: Array<[IssuerState, string[]]> = [
    ['SIN_USUARIO', ['auth-svc']],
    ['PENDIENTE_ROSTRO', ['auth-svc', 'bio-svc']],
    ['PENDIENTE_TOTP', ['auth-svc']],
    ['PENDIENTE_CAMBIO_PASSWORD', ['auth-svc']],
    ['PENDIENTE_CONFIG_TOTP', ['auth-svc']],
    ['PENDIENTE_ENROLAMIENTO', ['auth-svc', 'bio-svc']],
    ['ACTIVA', [...AUDIENCES]],
  ];

  it.each(
    allowed.flatMap(([state, auds]) =>
      AUDIENCES.map((aud) => [state, aud, auds.includes(aud)] as const),
    ),
  )(
    'issuer rule (token-interno, TOK-017 pending in its change): state %s, aud %s → allowed=%s',
    async (state, aud, isAllowed) => {
      const result = issuer.issue(state, aud, { sub: USER, roles: [] });

      if (isAllowed) {
        await expect(result).resolves.toEqual(expect.any(String));
      } else {
        await expect(result).rejects.toThrow('not allowed');
      }
    },
  );

  it.each(DOMAIN)(
    'issuer rule (token-interno, TOK-017 pending in its change): never signs for %s outside ACTIVA',
    async (aud) => {
      for (const [state] of allowed.filter(([s]) => s !== 'ACTIVA')) {
        await expect(issuer.issue(state, aud, { sub: USER, roles: [] })).rejects.toThrow();
      }
    },
  );

  it('issuer rule (token-interno, TOK-017 pending in its change): refuses an unknown state and an unknown audience (fail closed)', async () => {
    await expect(
      issuer.issue('OTRA' as IssuerState, 'auth-svc', { sub: USER, roles: [] }),
    ).rejects.toThrow();
    await expect(issuer.issue('ACTIVA', 'otro-svc' as 'auth-svc', claims)).rejects.toThrow();
  });
});
