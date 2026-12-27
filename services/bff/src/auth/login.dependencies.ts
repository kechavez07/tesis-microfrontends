import type { KeyObject } from 'node:crypto';

/**
 * Consumes an assertion `jti` exactly once (ADR-0012, step 5). Redis implements it as
 * `SET jti:<jti> 1 NX EX <ttl>`; `consume` resolves to false when the `jti` was already used.
 */
export interface AssertionReplayStore {
  consume(jti: string, ttlSeconds: number): Promise<boolean>;
}

export interface LoginDependencies {
  /** Base URL of `auth-svc` on `net-app`, without a trailing slash. */
  authSvcUrl: string;
  /** ES256 private key of the internal token issuer (R4, R12). */
  internalSigningKey: KeyObject;
  /** ES256 public key of `auth-svc`, used only to verify login assertions (ADR-0012). */
  assertionPublicKey: KeyObject;
  assertionReplay: AssertionReplayStore;
  /**
   * Peers whose `X-Forwarded-For` is believed (`edge-proxy` only). Any other peer is taken
   * at face value: the client IP is never read from a header it can forge.
   */
  trustedProxies: string[];
}
