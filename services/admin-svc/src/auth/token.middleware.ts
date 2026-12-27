import type { NextFunction, Request, Response } from 'express';
import { createRemoteJWKSet, type JWTVerifyGetKey, jwtVerify } from 'jose';
import type { WriteLog } from '../logging';

const ISSUER = 'https://bff.internal';
const AUDIENCE = 'admin-svc';
const CLOCK_TOLERANCE_S = 30;
const MAX_LIFETIME_S = 300;

/** What the rest of the request may know about the caller (`res.locals.caller`). */
export interface Caller {
  /** The received token: it authenticates the calls to the bff internal API. */
  token: string;
  roles: string[];
}

/** contracts/token-interno/contrato.md, "Validación obligatoria en cada consumidor", steps 1–6. */
async function verify(token: string, keys: JWTVerifyGetKey): Promise<Caller> {
  const { payload } = await jwtVerify(token, keys, {
    algorithms: ['ES256'],
    typ: 'at+jwt',
    issuer: ISSUER,
    audience: AUDIENCE,
    clockTolerance: CLOCK_TOLERANCE_S,
    requiredClaims: ['sub', 'iat', 'exp'],
  });
  const { sub, aud, iat, exp, roles } = payload;
  // jose also accepts a list that contains the audience; the contract allows one value only.
  if (typeof aud !== 'string' || (exp as number) - (iat as number) > MAX_LIFETIME_S) {
    throw new Error('invalid token');
  }
  // `sub=bff` only opens the password endpoint of auth-svc (TOK-016).
  if (typeof sub !== 'string' || sub === 'bff') {
    throw new Error('invalid subject');
  }
  return { token, roles: Array.isArray(roles) ? (roles as string[]) : [] };
}

/** Fails closed: any problem is a 401 without detail, recorded without the token (R11). */
export function internalToken(bffUrl: string, writeLog: WriteLog) {
  const keys = createRemoteJWKSet(new URL('/internal/jwks.json', bffUrl));

  return async (req: Request, res: Response, next: NextFunction): Promise<void> => {
    const token = /^Bearer (\S+)$/.exec(req.get('authorization') ?? '')?.[1];
    try {
      if (!token) {
        throw new Error('missing token');
      }
      res.locals.caller = await verify(token, keys);
    } catch {
      writeLog(
        JSON.stringify({
          time: new Date().toISOString(),
          level: 'warn',
          correlation_id: res.locals.correlationId as string,
          event: 'internal_token_rejected',
        }),
      );
      res.status(401).json({ error: 'no_autorizado' });
      return;
    }
    next();
  };
}
