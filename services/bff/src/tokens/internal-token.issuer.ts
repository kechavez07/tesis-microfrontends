import { createPublicKey, randomUUID, type KeyObject } from 'node:crypto';
import { calculateJwkThumbprint, jwtVerify, SignJWT, type JWTPayload } from 'jose';
import type { Role } from '../session/session.repository';

export type Audience = 'auth-svc' | 'bio-svc' | 'admin-svc' | 'academico-svc' | 'biblioteca-svc';

export type IssuerState =
  | 'SIN_USUARIO'
  | 'PENDIENTE_ROSTRO'
  | 'PENDIENTE_TOTP'
  | 'PENDIENTE_CAMBIO_PASSWORD'
  | 'PENDIENTE_CONFIG_TOTP'
  | 'PENDIENTE_ENROLAMIENTO'
  | 'ACTIVA';

export interface TokenClaims {
  /** `usuario.id`, or `bff` for the password call, where there is no user yet. */
  sub: string;
  roles: Role[];
  /** Only for sessions; login and presession calls carry none. */
  amr?: string[];
  /** Hash of the session identifier; mandatory for `aud=admin-svc` (ADR-0020). */
  sid?: string;
  /** Actor of a token exchange (ADR-0020). */
  act?: { sub: string };
  /** Epoch seconds: `exp` never goes past it (an exchanged token cannot outlive its origin). */
  notAfter?: number;
}

const TTL_SECONDS = 300;
const ISSUER = 'https://bff.internal';

// contracts/token-interno/contrato.md, "Regla del emisor (TOK-017)".
const ALLOWED: Record<IssuerState, readonly Audience[]> = {
  SIN_USUARIO: ['auth-svc'],
  PENDIENTE_ROSTRO: ['auth-svc', 'bio-svc'],
  PENDIENTE_TOTP: ['auth-svc'],
  PENDIENTE_CAMBIO_PASSWORD: ['auth-svc'],
  PENDIENTE_CONFIG_TOTP: ['auth-svc'],
  PENDIENTE_ENROLAMIENTO: ['auth-svc', 'bio-svc'],
  ACTIVA: ['auth-svc', 'bio-svc', 'admin-svc', 'academico-svc', 'biblioteca-svc'],
};

export interface PublicJwk {
  kty: string;
  crv: string;
  x: string;
  y: string;
  /** RFC 7638 thumbprint: stable across restarts, new on every key rotation. */
  kid: string;
}

/** Copies the public members one by one, so the private `d` can never slip through. */
async function toPublicJwk(privateKey: KeyObject): Promise<PublicJwk> {
  const exported = createPublicKey(privateKey).export({ format: 'jwk' });
  const { kty, crv, x, y } = exported as Omit<PublicJwk, 'kid'>;
  return { kty, crv, x, y, kid: await calculateJwkThumbprint({ kty, crv, x, y }) };
}

/** The only signer of internal tokens (D5): a new one per call, one `aud`, ES256, ≤ 300 s. */
export class InternalTokenIssuer {
  private readonly published: Promise<PublicJwk>;

  constructor(
    private readonly key: KeyObject,
    private readonly now: () => number = Date.now,
  ) {
    this.published = toPublicJwk(key);
  }

  /** What consumers verify with; published at `/internal/jwks.json`. */
  publicJwk(): Promise<PublicJwk> {
    return this.published;
  }

  /**
   * Validates a token this issuer signed, as a consumer would (contract, steps 1-6).
   * Rejects with anything that is not a valid token for `aud`.
   */
  async verify(token: string, aud: Audience): Promise<JWTPayload> {
    const { payload } = await jwtVerify(token, createPublicKey(this.key), {
      algorithms: ['ES256'],
      typ: 'at+jwt',
      issuer: ISSUER,
      audience: aud,
      clockTolerance: 30,
      currentDate: new Date(this.now()),
    });
    if (payload.iat === undefined || (payload.exp as number) - payload.iat > TTL_SECONDS) {
      throw new Error('token lifetime above 300 s');
    }
    return payload;
  }

  /** Refuses, signing nothing, any state/audience pair the table does not list. */
  async issue(state: IssuerState, aud: Audience, claims: TokenClaims): Promise<string> {
    if (!Object.hasOwn(ALLOWED, state) || !ALLOWED[state].includes(aud)) {
      throw new Error('internal token not allowed for this state and audience');
    }
    const iat = Math.floor(this.now() / 1000);
    const payload = {
      roles: claims.roles,
      ...(claims.amr && { amr: claims.amr }),
      ...(claims.sid && { sid: claims.sid }),
      ...(claims.act && { act: claims.act }),
    };
    return new SignJWT(payload)
      .setProtectedHeader({ alg: 'ES256', typ: 'at+jwt', kid: (await this.published).kid })
      .setIssuer(ISSUER)
      .setSubject(claims.sub)
      .setAudience(aud)
      .setIssuedAt(iat)
      .setExpirationTime(Math.min(iat + TTL_SECONDS, claims.notAfter ?? Infinity))
      .setJti(randomUUID())
      .sign(this.key);
  }
}
