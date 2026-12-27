import { createHash, timingSafeEqual } from 'node:crypto';
import type { NextFunction, Request, Response } from 'express';
import { FACE_CAPTURE_PATHS } from '../auth/face-capture';
import type { WriteLog } from '../logging';
import { readCookie, SESSION_COOKIE } from './cookies';
import type { SessionService } from './session.service';

const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS']);

// bff-auth.yaml#CSRF: these have no session yet. Exact paths, never prefixes.
const PRESESSION_PATHS = new Set([
  '/bff/auth/password',
  '/bff/auth/password/cambio',
  '/bff/auth/totp',
  '/bff/auth/totp/configuracion',
  '/bff/auth/totp/configuracion/confirmacion',
  '/bff/auth/face/challenge',
  '/bff/auth/face/verify',
]);

// Called by admin-svc on net-app with a bearer token, never by a browser: no cookie, no Origin.
// The route authenticates the token itself and fails closed. Exact paths, never prefixes.
const INTERNAL_PATHS = new Set(['/internal/token/intercambio', '/internal/sesiones/revocacion']);

// R6: facial captures are the only multipart requests.
const MULTIPART_PATHS = new Set(FACE_CAPTURE_PATHS);

export interface CsrfOptions {
  appOrigin: string;
  sessions: SessionService;
  writeLog: WriteLog;
}

/**
 * Origin, method and Content-Type: the checks that need no store access. Shared with the
 * pending-enrolment gate, which must not read the store for a request this rejects.
 */
export function failedShapeCheck(
  req: Request,
  appOrigin: string,
): 'origin' | 'content_type' | null {
  if (SAFE_METHODS.has(req.method)) {
    return null;
  }
  const internal = req.method === 'POST' && INTERNAL_PATHS.has(req.path);
  if (!internal && req.get('origin') !== appOrigin) {
    return 'origin';
  }
  const expectedType = MULTIPART_PATHS.has(req.path) ? 'multipart/form-data' : 'application/json';
  if (req.get('content-type')?.split(';')[0].trim().toLowerCase() !== expectedType) {
    return 'content_type';
  }
  return null;
}

const digest = (value: string): Buffer => createHash('sha256').update(value).digest();

/** Comparing digests keeps the comparison constant-time for any input length. */
const sameSecret = (given: string, expected: string): boolean =>
  timingSafeEqual(digest(given), digest(expected));

/**
 * Protects every state-changing request, matched or not, so that a new route is covered
 * by default. Order: Origin and Content-Type (no store access), then session and token.
 */
export function csrfProtection({ appOrigin, sessions, writeLog }: CsrfOptions) {
  // Event and route only: never header values or exception messages (R11).
  const record = (req: Request, res: Response, level: 'warn' | 'error', event: string): void => {
    writeLog(
      JSON.stringify({
        time: new Date().toISOString(),
        level,
        event,
        correlation_id: res.locals.correlationId,
        method: req.method,
        path: req.path,
      }),
    );
  };

  // Audit entry of a rejected request (SES-005).
  const reject = (req: Request, res: Response, event: string): void => {
    record(req, res, 'warn', event);
    res.status(403).json({ error: 'prohibido' });
  };

  return async (req: Request, res: Response, next: NextFunction): Promise<void> => {
    if (SAFE_METHODS.has(req.method)) {
      next();
      return;
    }
    const failed = failedShapeCheck(req, appOrigin);
    if (failed) {
      reject(req, res, `${failed}_rejected`);
      return;
    }
    const internal = req.method === 'POST' && INTERNAL_PATHS.has(req.path);
    if (internal || (req.method === 'POST' && PRESESSION_PATHS.has(req.path))) {
      next();
      return;
    }
    try {
      const sid = readCookie(req.get('cookie'), SESSION_COOKIE);
      const session = sid ? await sessions.peek(sid) : null;
      if (!sid || !session) {
        res.status(401).json({ error: 'no_autenticado' });
        return;
      }
      if (!sameSecret(req.get('x-csrf-token') ?? '', session.csrfSecret)) {
        reject(req, res, 'csrf_token_rejected');
        return;
      }
      // Only accepted requests count as activity.
      await sessions.touch(sid);
      next();
    } catch {
      // Express middleware bypasses the Nest exception filter (R14).
      record(req, res, 'error', 'session_check_failed');
      res.status(500).json({ error: 'error_interno' });
    }
  };
}
