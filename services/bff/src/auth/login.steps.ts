import { BadGatewayException } from '@nestjs/common';
import type { Request, Response } from 'express';
import type { WriteLog } from '../logging';
import { expiredCookie, PRESESSION_COOKIE, sessionCookie } from '../session/cookies';
import type { NextFactor, PresessionRecord } from '../session/session.repository';
import type { SessionService } from '../session/session.service';
import type { InternalTokenIssuer, IssuerState } from '../tokens/internal-token.issuer';
import { type AssertionVerifier, InvalidAssertionError } from './assertion.verifier';
import type { AuthSvcClient } from './auth-svc.client';

export const LOGIN_RUNTIME = Symbol('LOGIN_RUNTIME');

export interface LoginRuntime {
  client: AuthSvcClient;
  issuer: InternalTokenIssuer;
  verifier: AssertionVerifier;
  writeLog: WriteLog;
}

/** A presession is in the state its next factor implies (contracts/openapi/bff-auth.yaml). */
export function stateOf(factor: NextFactor): IssuerState {
  switch (factor) {
    case 'FACE':
      return 'PENDIENTE_ROSTRO';
    case 'TOTP':
      return 'PENDIENTE_TOTP';
    case 'CAMBIO_PASSWORD':
      return 'PENDIENTE_CAMBIO_PASSWORD';
    case 'CONFIGURAR_TOTP':
      return 'PENDIENTE_CONFIG_TOTP';
  }
}

/** Event, correlation and `sesion_ref` only: never bodies, cookies, tokens or assertions (R11). */
export function logEvent(
  writeLog: WriteLog,
  res: Response,
  level: 'warn' | 'error',
  event: string,
  sesionRef?: string,
): void {
  writeLog(
    JSON.stringify({
      time: new Date().toISOString(),
      level,
      event,
      correlation_id: res.locals.correlationId,
      sesion_ref: sesionRef,
    }),
  );
}

export function failed(writeLog: WriteLog, res: Response, event: string): BadGatewayException {
  logEvent(writeLog, res, 'error', event);
  return new BadGatewayException();
}

/** The id of this request's log lines; always a UUID (logging.ts). */
export function requestIdOf(res: Response): string {
  return String(res.locals.correlationId);
}

/** `req.ip` honors X-Forwarded-For only from `trustedProxies`; otherwise it is the socket peer. */
export function clientIp(req: Request): string {
  return req.ip ?? req.socket.remoteAddress ?? '';
}

export function deny(res: Response): void {
  res.status(401).json({ error: 'verificacion_no_superada' });
}

export interface SecondFactorProof {
  presid: string;
  presession: PresessionRecord;
  asercion: string;
  /** Set when the route only accepts one second factor. */
  factor?: 'face' | 'otp';
  /** `PENDIENTE_ENROLAMIENTO` when the first TOTP was just confirmed (AUT-021). */
  estado?: 'ACTIVA' | 'PENDIENTE_ENROLAMIENTO';
}

/** Turns the assertion of a passed second factor into a session, or answers without one. */
export async function completeLogin(
  login: LoginRuntime,
  sessions: SessionService,
  res: Response,
  { presid, presession, asercion, factor, estado = 'ACTIVA' }: SecondFactorProof,
): Promise<void> {
  let verified;
  try {
    verified = await login.verifier.verify(asercion, presession.usuarioRef);
    if (factor && !verified.amr.includes(factor)) {
      throw new InvalidAssertionError();
    }
  } catch (error) {
    const rejected = error instanceof InvalidAssertionError;
    logEvent(login.writeLog, res, 'warn', rejected ? 'assertion_rejected' : 'assertion_failed');
    deny(res);
    return;
  }
  let profile;
  try {
    const token = await login.issuer.issue(estado, 'auth-svc', {
      sub: verified.sub,
      roles: verified.roles,
      amr: verified.amr,
    });
    profile = await login.client.profile({ token, requestId: requestIdOf(res) });
  } catch {
    throw failed(login.writeLog, res, 'profile_failed');
  }
  if (profile.usuarioId !== verified.sub) {
    throw failed(login.writeLog, res, 'profile_mismatch');
  }
  // A matched face implies an enrolled one: that profile is inconsistent, so it fails closed.
  if (profile.enrolamientoRequerido && verified.amr.includes('face')) {
    throw failed(login.writeLog, res, 'enrolment_mismatch');
  }
  const sid = await sessions.activate(presid, {
    usuarioId: verified.sub,
    nombre: profile.nombre,
    roles: verified.roles,
    amr: verified.amr,
    // Password and TOTP without an enrolled face or a current consent may only enrol (AUT-023).
    estado: profile.enrolamientoRequerido ? 'PENDIENTE_ENROLAMIENTO' : estado,
  });
  if (!sid) {
    deny(res);
    return;
  }
  res
    .status(204)
    .set('Cache-Control', 'no-store')
    .append('Set-Cookie', sessionCookie(sid))
    .append('Set-Cookie', expiredCookie(PRESESSION_COOKIE))
    .end();
}
