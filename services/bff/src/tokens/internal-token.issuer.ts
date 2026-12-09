import { randomUUID, type KeyObject } from 'node:crypto';
import { SignJWT } from 'jose';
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

/** The only signer of internal tokens (D5): a new one per call, one `aud`, ES256, ≤ 300 s. */
export class InternalTokenIssuer {
  constructor(
    private readonly key: KeyObject,
    private readonly now: () => number = Date.now,
  ) {}

  /** Refuses, signing nothing, any state/audience pair the table does not list. */
  async issue(state: IssuerState, aud: Audience, claims: TokenClaims): Promise<string> {
    if (!Object.hasOwn(ALLOWED, state) || !ALLOWED[state].includes(aud)) {
      throw new Error('internal token not allowed for this state and audience');
    }
    const iat = Math.floor(this.now() / 1000);
    const payload = claims.amr ? { roles: claims.roles, amr: claims.amr } : { roles: claims.roles };
    return new SignJWT(payload)
      .setProtectedHeader({ alg: 'ES256', typ: 'at+jwt' })
      .setIssuer(ISSUER)
      .setSubject(claims.sub)
      .setAudience(aud)
      .setIssuedAt(iat)
      .setExpirationTime(iat + TTL_SECONDS)
      .setJti(randomUUID())
      .sign(this.key);
  }
}
