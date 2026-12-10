import type { KeyObject } from 'node:crypto';
import { jwtVerify } from 'jose';
import type { Role } from '../session/session.repository';
import type { AssertionReplayStore } from './login.dependencies';

const MAX_LIFETIME_SECONDS = 60;
// Small and explicit: it absorbs clock drift between auth-svc and the bff, nothing more.
const CLOCK_TOLERANCE_SECONDS = 5;
const ROLES: readonly string[] = ['ESTUDIANTE', 'DOCENTE', 'ADMIN', 'BIBLIOTECARIO'];

export interface VerifiedAssertion {
  sub: string;
  roles: Role[];
  amr: string[];
}

/** Any failure is the same error: the client is never told which check failed (R14). */
export class InvalidAssertionError extends Error {}

const isStringArray = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((item) => typeof item === 'string');

/** Two distinct factors: `pwd` plus `face` or `otp`, and nothing else (ADR-0012, step 4). */
const hasBothFactors = (amr: string[]): boolean =>
  amr.length === 2 && amr[0] === 'pwd' && (amr[1] === 'face' || amr[1] === 'otp');

/** ADR-0012: the five checks, in order, fail closed. */
export class AssertionVerifier {
  constructor(
    private readonly publicKey: KeyObject,
    private readonly replay: AssertionReplayStore,
    private readonly now: () => number = Date.now,
  ) {}

  async verify(assertion: string, expectedSub: string): Promise<VerifiedAssertion> {
    try {
      // Steps 1-3: signature with an ES256 allow list, typ, iss, aud and exp.
      const { payload } = await jwtVerify(assertion, this.publicKey, {
        algorithms: ['ES256'],
        typ: 'auth-assertion+jwt',
        issuer: 'auth-svc',
        audience: 'bff',
        currentDate: new Date(this.now()),
        clockTolerance: CLOCK_TOLERANCE_SECONDS,
        // `exp - iat` alone leaves a far-future `iat` valid: tie `iat` to the bff clock too.
        maxTokenAge: MAX_LIFETIME_SECONDS,
        requiredClaims: ['sub', 'iat', 'exp', 'jti'],
      });
      const { sub, iat, exp, jti, roles, amr } = payload;
      if (
        typeof sub !== 'string' ||
        sub !== expectedSub ||
        typeof iat !== 'number' ||
        typeof exp !== 'number' ||
        typeof jti !== 'string' ||
        exp - iat > MAX_LIFETIME_SECONDS ||
        !isStringArray(roles) ||
        !roles.every((role) => ROLES.includes(role)) ||
        !isStringArray(amr) ||
        !hasBothFactors(amr)
      ) {
        throw new InvalidAssertionError();
      }
      // Step 5, only after everything else held, so a bad assertion never spends a good jti.
      // Capped whatever `exp` says: the jti never outlives the longest valid assertion.
      const ttl = Math.min(
        Math.max(1, Math.ceil(exp - this.now() / 1000)),
        MAX_LIFETIME_SECONDS + CLOCK_TOLERANCE_SECONDS,
      );
      if (!(await this.replay.consume(jti, ttl))) {
        throw new InvalidAssertionError();
      }
      return { sub, roles: roles as Role[], amr };
    } catch (error) {
      if (error instanceof InvalidAssertionError) {
        throw error;
      }
      throw new InvalidAssertionError();
    }
  }
}
