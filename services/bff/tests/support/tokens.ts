import { generateKeyPairSync, randomUUID, type KeyObject } from 'node:crypto';
import { jwtVerify, SignJWT, type JWTPayload, type JWTVerifyResult } from 'jose';
import type { AssertionReplayStore } from '../../src/auth/login.dependencies';

export const newKeyPair = (): { privateKey: KeyObject; publicKey: KeyObject } =>
  generateKeyPairSync('ec', { namedCurve: 'prime256v1' });

export type AssertionAlg = 'ES256' | 'ES384' | 'HS256' | 'none';

export interface AssertionOptions {
  typ?: string;
  alg?: AssertionAlg;
  iss?: string;
  aud?: string;
  sub?: string;
  /** Any value: a malformed `roles` claim is a case under test. */
  roles?: unknown;
  amr?: string[];
  jti?: string;
  /** Epoch seconds. */
  iat: number;
  lifetime?: number;
  /** Ignored for `alg: 'none'`. */
  key: KeyObject | Uint8Array;
}

const base64url = (value: unknown): string =>
  Buffer.from(JSON.stringify(value)).toString('base64url');

/** Builds an `auth-svc` login assertion (ADR-0012); every field can be broken on purpose. */
export function signAssertion(o: AssertionOptions): Promise<string> {
  const header = { alg: o.alg ?? 'ES256', typ: o.typ ?? 'auth-assertion+jwt' };
  const payload = {
    // `in`, not `??`: an explicit null must reach the verifier.
    roles: 'roles' in o ? o.roles : ['ESTUDIANTE'],
    amr: o.amr ?? ['pwd', 'otp'],
    auth_time: o.iat,
    iss: o.iss ?? 'auth-svc',
    aud: o.aud ?? 'bff',
    sub: o.sub ?? '11111111-1111-4111-8111-111111111111',
    iat: o.iat,
    exp: o.iat + (o.lifetime ?? 60),
    jti: o.jti ?? randomUUID(),
  };
  if (header.alg === 'none') {
    return Promise.resolve(`${base64url(header)}.${base64url(payload)}.`);
  }
  return new SignJWT(payload).setProtectedHeader(header).sign(o.key);
}

/** Verifies an internal token the way a consumer would (contracts/token-interno). */
export const readInternalToken = (
  token: string,
  publicKey: KeyObject,
): Promise<JWTVerifyResult<JWTPayload>> =>
  jwtVerify(token, publicKey, { algorithms: ['ES256'], typ: 'at+jwt', clockTolerance: 1e9 });

export class InMemoryReplayStore implements AssertionReplayStore {
  readonly used = new Set<string>();
  /** The TTL each `jti` was stored with, in seconds. */
  readonly ttls = new Map<string, number>();
  async consume(jti: string, ttlSeconds: number): Promise<boolean> {
    if (this.used.has(jti)) {
      return false;
    }
    this.used.add(jti);
    this.ttls.set(jti, ttlSeconds);
    return true;
  }
}
