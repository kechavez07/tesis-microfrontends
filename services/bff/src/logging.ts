import { randomUUID } from 'node:crypto';
import type { NextFunction, Request, Response } from 'express';

export type WriteLog = (line: string) => void;

const SAFE_REQUEST_ID = /^[A-Za-z0-9._-]{1,128}$/;

/**
 * One JSON line per request (R11). Only the listed fields are logged: never headers,
 * query strings or bodies.
 */
export function requestLogger(writeLog: WriteLog) {
  return (req: Request, res: Response, next: NextFunction): void => {
    const incoming = req.get('x-request-id');
    const correlationId = incoming && SAFE_REQUEST_ID.test(incoming) ? incoming : randomUUID();
    const path = req.path;
    res.locals.correlationId = correlationId;
    res.once('finish', () => {
      writeLog(
        JSON.stringify({
          time: new Date().toISOString(),
          level: 'info',
          correlation_id: correlationId,
          method: req.method,
          path,
          status: res.statusCode,
        }),
      );
    });
    next();
  };
}
