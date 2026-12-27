import type { NextFunction, Request, Response } from 'express';
import type { WriteLog } from '../logging';
import { failedShapeCheck } from './csrf.middleware';
import { readCookie, SESSION_COOKIE } from './cookies';
import type { SessionService } from './session.service';

// bff-auth.yaml, "Lista blanca de PENDIENTE_ENROLAMIENTO": exact method and path, never a prefix.
// Anything else, including routes added later, is refused until someone lists it here.
const ALLOWED = new Set([
  'GET /bff/session',
  'POST /bff/auth/logout',
  'GET /bff/auth/condiciones',
  'POST /bff/auth/condiciones/aceptacion',
  'POST /bff/auth/face/enroll/challenge',
  'POST /bff/auth/face/enroll',
]);

export interface GateOptions {
  appOrigin: string;
  sessions: SessionService;
  writeLog: WriteLog;
}

/**
 * A session in `PENDIENTE_ENROLAMIENTO` is valid but may only enrol (SES-015, SES-016): 403,
 * not 401, so the shell does not publish `session:ended`. It reads the session without
 * renewing it; the CSRF middleware that follows decides what counts as activity.
 */
export function pendingEnrolmentGate({ appOrigin, sessions, writeLog }: GateOptions) {
  return async (req: Request, res: Response, next: NextFunction): Promise<void> => {
    // A malformed request is the CSRF middleware's to reject, audited and without the store.
    if (failedShapeCheck(req, appOrigin)) {
      next();
      return;
    }
    try {
      const sid = readCookie(req.get('cookie'), SESSION_COOKIE);
      const session = sid ? await sessions.peek(sid) : null;
      if (
        session?.estado !== 'PENDIENTE_ENROLAMIENTO' ||
        ALLOWED.has(`${req.method} ${req.path}`)
      ) {
        next();
        return;
      }
      writeLog(
        JSON.stringify({
          time: new Date().toISOString(),
          level: 'warn',
          event: 'pending_enrolment_route_rejected',
          correlation_id: res.locals.correlationId,
          method: req.method,
          path: req.path,
        }),
      );
      res.status(403).json({ error: 'prohibido' });
    } catch {
      // Express middleware bypasses the Nest exception filter (R14).
      writeLog(
        JSON.stringify({
          time: new Date().toISOString(),
          level: 'error',
          event: 'session_check_failed',
          correlation_id: res.locals.correlationId,
          method: req.method,
          path: req.path,
        }),
      );
      res.status(500).json({ error: 'error_interno' });
    }
  };
}
