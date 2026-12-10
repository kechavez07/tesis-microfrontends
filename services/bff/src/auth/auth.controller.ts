import { randomUUID } from 'node:crypto';
import {
  BadGatewayException,
  BadRequestException,
  Controller,
  ForbiddenException,
  HttpCode,
  Inject,
  Post,
  Req,
  Res,
} from '@nestjs/common';
import type { Request, Response } from 'express';
import type { WriteLog } from '../logging';
import {
  expiredCookie,
  PRESESSION_COOKIE,
  presessionCookie,
  readCookie,
  SESSION_COOKIE,
  sessionCookie,
} from '../session/cookies';
import type { NextFactor } from '../session/session.repository';
import { SessionService } from '../session/session.service';
import { InternalTokenIssuer, type IssuerState } from '../tokens/internal-token.issuer';
import { AssertionVerifier, InvalidAssertionError } from './assertion.verifier';
import type { AuthSvcClient } from './auth-svc.client';

export const LOGIN_RUNTIME = Symbol('LOGIN_RUNTIME');

export interface LoginRuntime {
  client: AuthSvcClient;
  issuer: InternalTokenIssuer;
  verifier: AssertionVerifier;
  writeLog: WriteLog;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TOTP_CODE = /^[0-9]{6}$/;

/** A presession is in the state its next factor implies (contracts/openapi/bff-auth.yaml). */
function stateOf(factor: NextFactor): IssuerState {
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

/** Exactly these keys: an unexpected field is a malformed request. */
function bodyOf(value: unknown, keys: string[]): Record<string, unknown> {
  if (
    typeof value !== 'object' ||
    value === null ||
    Array.isArray(value) ||
    Object.keys(value).some((key) => !keys.includes(key))
  ) {
    throw new BadRequestException();
  }
  return value as Record<string, unknown>;
}

const isText = (value: unknown, max: number): value is string =>
  typeof value === 'string' && value.length >= 1 && value.length <= max;

@Controller('bff/auth')
export class AuthController {
  constructor(
    @Inject(LOGIN_RUNTIME) private readonly login: LoginRuntime,
    @Inject(SessionService) private readonly sessions: SessionService,
  ) {}

  /** Event and correlation only: never bodies, cookies, tokens or assertions (R11). */
  private log(res: Response, level: 'warn' | 'error', event: string): void {
    this.login.writeLog(
      JSON.stringify({
        time: new Date().toISOString(),
        level,
        event,
        correlation_id: res.locals.correlationId,
      }),
    );
  }

  /** auth-svc requires a UUID; the browser-facing correlation id may be any safe string. */
  private requestId(res: Response): string {
    const incoming = String(res.locals.correlationId ?? '');
    return UUID.test(incoming) ? incoming : randomUUID();
  }

  /** `req.ip` honors X-Forwarded-For only from `trustedProxies`; otherwise it is the socket peer. */
  private clientIp(req: Request): string {
    return req.ip ?? req.socket.remoteAddress ?? '';
  }

  private failed(res: Response, event: string): BadGatewayException {
    this.log(res, 'error', event);
    return new BadGatewayException();
  }

  @Post('password')
  @HttpCode(200)
  async password(@Req() req: Request, @Res() res: Response): Promise<void> {
    const { email, ...rest } = bodyOf(req.body, ['email', 'password']);
    const secretInput = rest['password'];
    if (!isText(email, 254) || !EMAIL.test(email) || !isText(secretInput, 256)) {
      throw new BadRequestException();
    }
    let result;
    try {
      const token = await this.login.issuer.issue('SIN_USUARIO', 'auth-svc', {
        sub: 'bff',
        roles: [],
      });
      result = await this.login.client.verifyPassword(
        { token, requestId: this.requestId(res) },
        { email, password: secretInput, ip: this.clientIp(req) },
      );
    } catch {
      throw this.failed(res, 'auth_svc_failed');
    }
    res.set('Cache-Control', 'no-store');
    if (result.status === 'denied') {
      // One answer for unknown account, blocked account and wrong password (AUT-004).
      res.status(401).json({ error: 'credenciales_invalidas' });
      return;
    }
    const presid = await this.sessions.createPresession({
      usuarioRef: result.usuarioRef,
      sesionRef: result.sesionRef,
      siguienteFactor: result.siguienteFactor,
    });
    res
      .set('Set-Cookie', presessionCookie(presid))
      .json({ siguiente_factor: result.siguienteFactor });
  }

  @Post('totp')
  @HttpCode(204)
  async totp(@Req() req: Request, @Res() res: Response): Promise<void> {
    const denied = (): void => {
      res.status(401).json({ error: 'verificacion_no_superada' });
    };
    const presid = readCookie(req.get('cookie'), PRESESSION_COOKIE);
    if (!presid) {
      denied();
      return;
    }
    const { codigo } = bodyOf(req.body, ['codigo']);
    if (typeof codigo !== 'string' || !TOTP_CODE.test(codigo)) {
      throw new BadRequestException();
    }
    const presession = await this.sessions.getPresession(presid);
    if (!presession) {
      res.set('Set-Cookie', expiredCookie(PRESESSION_COOKIE));
      denied();
      return;
    }
    if (presession.siguienteFactor !== 'TOTP' && presession.siguienteFactor !== 'FACE') {
      throw new ForbiddenException();
    }
    const requestId = this.requestId(res);
    let asercion: string;
    try {
      const token = await this.login.issuer.issue(stateOf(presession.siguienteFactor), 'auth-svc', {
        sub: presession.usuarioRef,
        roles: [],
      });
      const result = await this.login.client.verifyTotp(
        { token, requestId },
        { sesionRef: presession.sesionRef, codigo, ip: this.clientIp(req) },
      );
      if (result.status === 'denied') {
        if (result.presesionTerminada) {
          await this.sessions.deletePresession(presid);
          res.set('Set-Cookie', expiredCookie(PRESESSION_COOKIE));
        }
        denied();
        return;
      }
      asercion = result.asercion;
    } catch {
      throw this.failed(res, 'auth_svc_failed');
    }
    let verified;
    try {
      verified = await this.login.verifier.verify(asercion, presession.usuarioRef);
    } catch (error) {
      this.log(
        res,
        'warn',
        error instanceof InvalidAssertionError ? 'assertion_rejected' : 'assertion_failed',
      );
      denied();
      return;
    }
    let profile;
    try {
      const token = await this.login.issuer.issue('ACTIVA', 'auth-svc', {
        sub: verified.sub,
        roles: verified.roles,
        amr: verified.amr,
      });
      profile = await this.login.client.profile({ token, requestId });
    } catch {
      throw this.failed(res, 'profile_failed');
    }
    if (profile.usuarioId !== verified.sub) {
      throw this.failed(res, 'profile_mismatch');
    }
    if (profile.enrolamientoRequerido) {
      // PENDIENTE_ENROLAMIENTO does not exist yet (change `primer-ingreso-y-enrolamiento`):
      // an ACTIVA session for an unenrolled user would be wrong, so the login fails closed.
      throw this.failed(res, 'enrolment_not_supported');
    }
    const sid = await this.sessions.activate(presid, {
      usuarioId: verified.sub,
      nombre: profile.nombre,
      roles: verified.roles,
      amr: verified.amr,
      estado: 'ACTIVA',
    });
    if (!sid) {
      denied();
      return;
    }
    res
      .set('Cache-Control', 'no-store')
      .append('Set-Cookie', sessionCookie(sid))
      .append('Set-Cookie', expiredCookie(PRESESSION_COOKIE))
      .end();
  }

  /** CSRF and session validity are checked before this runs (csrf.middleware). */
  @Post('logout')
  @HttpCode(204)
  async logout(@Req() req: Request, @Res() res: Response): Promise<void> {
    const sid = readCookie(req.get('cookie'), SESSION_COOKIE);
    const record = sid ? await this.sessions.peek(sid) : null;
    if (!sid || !record) {
      res.status(401).json({ error: 'no_autenticado' });
      return;
    }
    // Local revocation first: whatever happens to auth-svc, this cookie is dead.
    await this.sessions.revoke(sid);
    try {
      const token = await this.login.issuer.issue(record.estado, 'auth-svc', {
        sub: record.usuarioId,
        roles: record.roles,
        amr: record.amr,
      });
      await this.login.client.revokeSession(
        { token, requestId: this.requestId(res) },
        { sesionRef: record.sesionRef },
      );
    } catch {
      // `revocada_en` stays pending in auth-db; the session no longer exists in Redis.
      this.log(res, 'error', 'revocation_pending');
    }
    res.status(204).set('Set-Cookie', expiredCookie(SESSION_COOKIE)).end();
  }
}
