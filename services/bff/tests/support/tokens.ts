import { generateKeyPairSync, randomUUID, type KeyObject } from 'node:crypto';
import { jwtVerify, SignJWT, type JWTPayload, type JWTVerifyResult } from 'jose';
import type { AssertionReplayStore } from '../../src/auth/login.dependencies';

export const newKeyPair = (): { privateKey: KeyObject; publicKey: KeyObject } =>
  generateKeyPairSync('ec', { namedCurve: 'prime256v1' });

export interface AssertionOptions {
  typ?: string;
  iss?: string;
  aud?: string;
  sub?: string;
  roles?: string[];
  amr?: string[];
  jti?: string;
  /** Epoch seconds. */
  iat: number;
  lifetime?: number;
  key: KeyObject;
}

/** Builds an `auth-svc` login assertion (ADR-0012); every field can be broken on purpose. */
export function signAssertion(o: AssertionOptions): Promise<string> {
  return new SignJWT({
    roles: o.roles ?? ['ESTUDIANTE'],
    amr: o.amr ?? ['pwd', 'otp'],
    auth_time: o.iat,
  })
    .setProtectedHeader({ alg: 'ES256', typ: o.typ ?? 'auth-assertion+jwt' })
    .setIssuer(o.iss ?? 'auth-svc')
    .setAudience(o.aud ?? 'bff')
    .setSubject(o.sub ?? '11111111-1111-4111-8111-111111111111')
    .setIssuedAt(o.iat)
    .setExpirationTime(o.iat + (o.lifetime ?? 60))
    .setJti(o.jti ?? randomUUID())
    .sign(o.key);
}

/** Verifies an internal token the way a consumer would (contracts/token-interno). */
export const readInternalToken = (
  token: string,
  publicKey: KeyObject,
): Promise<JWTVerifyResult<JWTPayload>> =>
  jwtVerify(token, publicKey, { algorithms: ['ES256'], typ: 'at+jwt', clockTolerance: 1e9 });

export class InMemoryReplayStore implements AssertionReplayStore {
  readonly used = new Set<string>();
  async consume(jti: string): Promise<boolean> {
    if (this.used.has(jti)) {
      return false;
    }
    this.used.add(jti);
    return true;
  }
}
