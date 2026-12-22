import {
  BadRequestException,
  Controller,
  ForbiddenException,
  Get,
  HttpCode,
  Inject,
  Post,
  Req,
  Res,
} from '@nestjs/common';
import type { Request, Response } from 'express';
import { expiredCookie, PRESESSION_COOKIE, readCookie, SESSION_COOKIE } from '../session/cookies';
import type { NextFactor, PresessionRecord, SessionRecord } from '../session/session.repository';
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

const isText = (value: unknown, min: number, max: number): value is string =>
  typeof value === 'string' && value.length >= min && value.length <= max;

interface WaitingPresession {
  presid: string;
  presession: PresessionRecord;
}

/**
 * First login (`primer-ingreso-y-enrolamiento`): temporary password, TOTP set-up and the
 * biometric consent. Presession routes carry no CSRF secret yet (bff-auth.yaml#CSRF); the
 * ones on a session are covered by csrf.middleware and the allow list of the gate.
 */
@Controller('bff/auth')
export class FirstLoginController {
  constructor(
    @Inject(LOGIN_RUNTIME) private readonly login: LoginRuntime,
    @Inject(SessionService) private readonly sessions: SessionService,
  ) {}

  /** The presession waiting for `factor`, or `null` once a 401 is sent. A wrong step is 403. */
  private async presessionFor(
    req: Request,
    res: Response,
    factor: NextFactor,
  ): Promise<WaitingPresession | null> {
    const presid = readCookie(req.get('cookie'), PRESESSION_COOKIE);
    const presession = presid ? await this.sessions.getPresession(presid) : null;
    if (!presid || !presession) {
      res.set('Set-Cookie', expiredCookie(PRESESSION_COOKIE));
      res.status(401).json({ error: 'no_autenticado' });
      return null;
    }
    if (presession.siguienteFactor !== factor) {
      throw new ForbiddenException();
    }
    return { presid, presession };
  }

  /** One new token per call, with the `aud` of the destination (R4). */
  private presessionContext(res: Response, presession: PresessionRecord) {
    return this.login.issuer
      .issue(stateOf(presession.siguienteFactor), 'auth-svc', {
        sub: presession.usuarioRef,
        roles: [],
      })
      .then((token) => ({ token, requestId: requestIdOf(res) }));
  }

  /** The live session of this request, in `state`. Another state is 403, no session is 401. */
  private async sessionIn(
    req: Request,
    res: Response,
    state: SessionRecord['estado'],
  ): Promise<SessionRecord | null> {
    const sid = readCookie(req.get('cookie'), SESSION_COOKIE);
    const live = sid ? await this.sessions.touch(sid) : null;
    if (!live) {
      res.status(401).json({ error: 'no_autenticado' });
      return null;
    }
    if (live.record.estado !== state) {
      throw new ForbiddenException();
    }
    return live.record;
  }

  private async finishPresession(res: Response, presid: string): Promise<void> {
    await this.sessions.deletePresession(presid);
    res.set('Set-Cookie', expiredCookie(PRESESSION_COOKIE));
  }

  @Post('password/cambio')
  @HttpCode(200)
  async changePassword(@Req() req: Request, @Res() res: Response): Promise<void> {
    const waiting = await this.presessionFor(req, res, 'CAMBIO_PASSWORD');
    if (!waiting) {
      return;
    }
    const body = bodyOf(req.body, ['password_actual', 'password_nueva']);
    const { password_actual: actual, password_nueva: nueva } = body;
    // Out of range is rejected here with no call; "different from the current one" is auth-svc's.
    if (!isText(actual, 1, 256) || !isText(nueva, 12, 256)) {
      throw new BadRequestException();
    }
    const { presid, presession } = waiting;
    let result;
    try {
      result = await this.login.client.changePassword(
        await this.presessionContext(res, presession),
        {
          sesionRef: presession.sesionRef,
          passwordActual: actual,
          passwordNueva: nueva,
          ip: clientIp(req),
        },
      );
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
    }
    res.set('Cache-Control', 'no-store');
    if (result.status === 'rejected') {
      if (result.code === 400) {
        throw new BadRequestException();
      }
      if (result.code === 403) {
        throw new ForbiddenException();
      }
      if (result.presesionTerminada) {
        await this.finishPresession(res, presid);
      }
      res.status(401).json({ error: 'credenciales_invalidas' });
      return;
    }
    const factor: NextFactor = result.siguienteFactor === 'TOTP' ? 'TOTP' : 'CONFIGURAR_TOTP';
    if (!(await this.sessions.advancePresession(presid, factor))) {
      // It expired while auth-svc worked: the password did change, the user starts again.
      res.set('Set-Cookie', expiredCookie(PRESESSION_COOKIE));
      res.status(401).json({ error: 'no_autenticado' });
      return;
    }
    res.json({ siguiente_factor: factor });
  }

  @Post('totp/configuracion')
  @HttpCode(200)
  async setupTotp(@Req() req: Request, @Res() res: Response): Promise<void> {
    const waiting = await this.presessionFor(req, res, 'CONFIGURAR_TOTP');
    if (!waiting) {
      return;
    }
    const { presid, presession } = waiting;
    let result;
    try {
      result = await this.login.client.setupTotp(
        await this.presessionContext(res, presession),
        presession.sesionRef,
      );
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
    }
    if (result.status === 'rejected') {
      if (result.code === 403) {
        throw new ForbiddenException();
      }
      if (result.presesionTerminada) {
        await this.finishPresession(res, presid);
      }
      res.status(401).json({ error: 'no_autenticado' });
      return;
    }
    // The URI is the only secret that reaches the browser: never cached, never logged (R11).
    res.set('Cache-Control', 'no-store').json({ otpauth_uri: result.otpauthUri });
  }

  @Post('totp/configuracion/confirmacion')
  @HttpCode(204)
  async confirmTotp(@Req() req: Request, @Res() res: Response): Promise<void> {
    const presid = readCookie(req.get('cookie'), PRESESSION_COOKIE);
    if (!presid) {
      deny(res);
      return;
    }
    const { codigo } = bodyOf(req.body, ['codigo']);
    if (typeof codigo !== 'string' || !TOTP_CODE.test(codigo)) {
      throw new BadRequestException();
    }
    const waiting = await this.presessionFor(req, res, 'CONFIGURAR_TOTP');
    if (!waiting) {
      return;
    }
    const { presession } = waiting;
    let asercion: string;
    try {
      const result = await this.login.client.confirmTotp(
        await this.presessionContext(res, presession),
        { sesionRef: presession.sesionRef, codigo, ip: clientIp(req) },
      );
      if (result.status === 'denied') {
        if (result.presesionTerminada) {
          await this.finishPresession(res, presid);
        }
        deny(res);
        return;
      }
      asercion = result.asercion;
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
    }
    await completeLogin(this.login, this.sessions, res, {
      presid,
      presession,
      asercion,
      factor: 'otp',
      estado: 'PENDIENTE_ENROLAMIENTO',
    });
  }

  private sessionContext(res: Response, record: SessionRecord) {
    return this.login.issuer
      .issue(record.estado, 'auth-svc', {
        sub: record.usuarioId,
        roles: record.roles,
        amr: record.amr,
      })
      .then((token) => ({ token, requestId: requestIdOf(res) }));
  }

  @Get('condiciones')
  async conditions(@Req() req: Request, @Res() res: Response): Promise<void> {
    const record = await this.sessionIn(req, res, 'PENDIENTE_ENROLAMIENTO');
    if (!record) {
      return;
    }
    let result;
    try {
      result = await this.login.client.conditions(await this.sessionContext(res, record));
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
    }
    if ('status' in result) {
      res.status(401).json({ error: 'no_autenticado' });
      return;
    }
    res.set('Cache-Control', 'no-store').json({ version: result.version, texto: result.texto });
  }

  /** CSRF and session validity are checked before this runs (csrf.middleware). */
  @Post('condiciones/aceptacion')
  @HttpCode(204)
  async acceptConditions(@Req() req: Request, @Res() res: Response): Promise<void> {
    const record = await this.sessionIn(req, res, 'PENDIENTE_ENROLAMIENTO');
    if (!record) {
      return;
    }
    const { version } = bodyOf(req.body, ['version']);
    if (!isText(version, 1, 32)) {
      throw new BadRequestException();
    }
    let result;
    try {
      result = await this.login.client.acceptConditions(await this.sessionContext(res, record), {
        sesionRef: record.sesionRef,
        version,
        ip: clientIp(req),
      });
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
    }
    if (result.status === 'rejected') {
      if (result.code === 400) {
        throw new BadRequestException();
      }
      if (result.code === 403) {
        throw new ForbiddenException();
      }
      res.status(401).json({ error: 'no_autenticado' });
      return;
    }
    res.status(204).end();
  }

  /** CSRF and session validity are checked before this runs (csrf.middleware). */
  @Post('consentimiento/revocacion')
  @HttpCode(204)
  async revokeConsent(@Req() req: Request, @Res() res: Response): Promise<void> {
    const record = await this.sessionIn(req, res, 'ACTIVA');
    if (!record) {
      return;
    }
    let result;
    try {
      const claims = { sub: record.usuarioId, roles: record.roles, amr: record.amr };
      result = await this.login.client.revokeConsent(
        {
          token: await this.login.issuer.issue(record.estado, 'auth-svc', claims),
          bioToken: await this.login.issuer.issue(record.estado, 'bio-svc', claims),
          requestId: requestIdOf(res),
        },
        { sesionRef: record.sesionRef, ip: clientIp(req) },
      );
    } catch {
      // Nothing is revoked here: the consent is still granted in auth-db (BIO-025).
      logEvent(this.login.writeLog, res, 'error', 'consent_revocation_failed');
      res.status(503).json({ error: 'intente_mas_tarde' });
      return;
    }
    if (result.status === 'rejected') {
      if (result.code === 403) {
        throw new ForbiddenException();
      }
      res.status(401).json({ error: 'no_autenticado' });
      return;
    }
    await this.sessions.revokeUser(record.usuarioId);
    res.status(204).set('Set-Cookie', expiredCookie(SESSION_COOKIE)).end();
  }
}
