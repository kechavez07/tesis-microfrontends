import type { NextFunction, Request, Response } from 'express';
import type { WriteLog } from '../logging';
import { expiredCookie, PRESESSION_COOKIE, readCookie } from '../session/cookies';
import type { PresessionRecord } from '../session/session.repository';
import type { SessionService } from '../session/session.service';
import { deny, logEvent } from './login.steps';

/** What the guard leaves in `res.locals` for the handler. */
export interface FaceLogin {
  presid: string;
  presession: PresessionRecord;
}

/**
 * Runs before the body parser of `/bff/auth/face/verify`: `Origin` can be forged outside a
 * browser, so without a presession waiting for the face not one byte of the capture is
 * buffered. Enrolment needs no equivalent: the CSRF middleware already asks for a session.
 */
export function requireFacePresession(sessions: SessionService, writeLog: WriteLog) {
  return async (req: Request, res: Response, next: NextFunction): Promise<void> => {
    try {
      const presid = readCookie(req.get('cookie'), PRESESSION_COOKIE);
      const presession = presid ? await sessions.getPresession(presid) : null;
      if (!presid || !presession) {
        res.set('Set-Cookie', expiredCookie(PRESESSION_COOKIE));
        deny(res);
        return;
      }
      if (presession.siguienteFactor !== 'FACE') {
        res.status(403).json({ error: 'prohibido' });
        return;
      }
      res.locals.faceLogin = { presid, presession } satisfies FaceLogin;
      next();
    } catch {
      // Express middleware bypasses the Nest exception filter (R14).
      logEvent(writeLog, res, 'error', 'session_check_failed');
      res.status(500).json({ error: 'error_interno' });
    }
  };
}
