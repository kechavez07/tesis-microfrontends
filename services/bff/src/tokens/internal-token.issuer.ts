import { createPublicKey, randomUUID, type KeyObject } from 'node:crypto';
import { calculateJwkThumbprint, SignJWT } from 'jose';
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
    };
    return new SignJWT(payload)
      .setProtectedHeader({ alg: 'ES256', typ: 'at+jwt', kid: (await this.published).kid })
      .setIssuer(ISSUER)
      .setSubject(claims.sub)
      .setAudience(aud)
      .setIssuedAt(iat)
      .setExpirationTime(iat + TTL_SECONDS)
      .setJti(randomUUID())
      .sign(this.key);
  }
}
