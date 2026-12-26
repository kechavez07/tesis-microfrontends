import {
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
import {
  expiredCookie,
  PRESESSION_COOKIE,
  presessionCookie,
  readCookie,
  SESSION_COOKIE,
} from '../session/cookies';
import { SessionService } from '../session/session.service';
import {
  clientIp,
  completeLogin,
  deny,
  failed,
  LOGIN_RUNTIME,
  logEvent,
  type LoginRuntime,
  requestIdOf,
  stateOf,
} from './login.steps';

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const TOTP_CODE = /^[0-9]{6}$/;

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
        { token, requestId: requestIdOf(res) },
        { email, password: secretInput, ip: clientIp(req) },
      );
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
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
    const presid = readCookie(req.get('cookie'), PRESESSION_COOKIE);
    if (!presid) {
      deny(res);
      return;
    }
    const { codigo } = bodyOf(req.body, ['codigo']);
    if (typeof codigo !== 'string' || !TOTP_CODE.test(codigo)) {
      throw new BadRequestException();
    }
    const presession = await this.sessions.getPresession(presid);
    if (!presession) {
      res.set('Set-Cookie', expiredCookie(PRESESSION_COOKIE));
      deny(res);
      return;
    }
    if (presession.siguienteFactor !== 'TOTP' && presession.siguienteFactor !== 'FACE') {
      throw new ForbiddenException();
    }
    const requestId = requestIdOf(res);
    let asercion: string;
    try {
      const token = await this.login.issuer.issue(stateOf(presession.siguienteFactor), 'auth-svc', {
        sub: presession.usuarioRef,
        roles: [],
      });
      const result = await this.login.client.verifyTotp(
        { token, requestId },
        { sesionRef: presession.sesionRef, codigo, ip: clientIp(req) },
      );
      if (result.status === 'denied') {
        if (result.presesionTerminada) {
          await this.sessions.deletePresession(presid);
          res.set('Set-Cookie', expiredCookie(PRESESSION_COOKIE));
        }
        deny(res);
        return;
      }
      asercion = result.asercion;
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
    }
    await completeLogin(this.login, this.sessions, res, { presid, presession, asercion });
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
        { token, requestId: requestIdOf(res) },
        { sesionRef: record.sesionRef },
      );
    } catch {
      // `revocada_en` stays pending in auth-db; the session no longer exists in Redis.
      logEvent(this.login.writeLog, res, 'error', 'revocation_pending', record.sesionRef);
    }
    res.status(204).set('Set-Cookie', expiredCookie(SESSION_COOKIE)).end();
  }
}
