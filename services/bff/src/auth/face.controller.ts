import { Controller, ForbiddenException, Inject, Post, Req, Res } from '@nestjs/common';
import type { Request, Response } from 'express';
import {
  expiredCookie,
  PRESESSION_COOKIE,
  readCookie,
  SESSION_COOKIE,
  sessionCookie,
} from '../session/cookies';
import type { SessionRecord } from '../session/session.repository';
import { SessionService } from '../session/session.service';
import type { IssuerState, TokenClaims } from '../tokens/internal-token.issuer';
import type { ChallengeResult, FaceEnrollResult, FaceVerifyResult } from './auth-svc.client';
import { parseCapture, toAuthSvcForm } from './face-capture';
import type { FaceLogin } from './face-presession.guard';
import {
  clientIp,
  completeLogin,
  failed,
  LOGIN_RUNTIME,
  type LoginRuntime,
  requestIdOf,
  stateOf,
} from './login.steps';

// Generic bodies of bff-auth.yaml, built here: nothing auth-svc says is passed through (R14).
const REJECTIONS = {
  401: 'verificacion_no_superada',
  403: 'prohibido',
  409: 'reto_invalido',
  422: 'enrolamiento_no_superado',
  429: 'intente_mas_tarde',
  503: 'intente_mas_tarde',
} as const;

function sendChallenge(res: Response, result: ChallengeResult): void {
  if (result.status === 'rejected') {
    if (result.retryAfter) {
      res.set('Retry-After', result.retryAfter);
    }
    res.status(result.code).json({ error: REJECTIONS[result.code] });
    return;
  }
  res.status(201).set('Cache-Control', 'no-store').json(result.challenge);
}

@Controller('bff/auth/face')
export class FaceController {
  constructor(
    @Inject(LOGIN_RUNTIME) private readonly login: LoginRuntime,
    @Inject(SessionService) private readonly sessions: SessionService,
  ) {}

  /** One new token per audience for this call (R4): auth-svc forwards the second to bio-svc. */
  private async context(res: Response, state: IssuerState, claims: TokenClaims) {
    return {
      token: await this.login.issuer.issue(state, 'auth-svc', claims),
      bioToken: await this.login.issuer.issue(state, 'bio-svc', claims),
      requestId: requestIdOf(res),
    };
  }

  /** The session that may enrol, or `null` once a 401 is sent. */
  private async enrolmentSession(req: Request, res: Response): Promise<SessionRecord | null> {
    const sid = readCookie(req.get('cookie'), SESSION_COOKIE);
    const record = sid ? await this.sessions.peek(sid) : null;
    if (!record) {
      res.status(401).json({ error: 'no_autenticado' });
      return null;
    }
    // BIO-012: enrolling needs password plus TOTP; a face login cannot replace the face.
    if (!record.amr.includes('pwd') || !record.amr.includes('otp')) {
      throw new ForbiddenException();
    }
    return record;
  }

  private enrolmentContext(res: Response, record: SessionRecord) {
    return this.context(res, record.estado, {
      sub: record.usuarioId,
      roles: record.roles,
      amr: record.amr,
    });
  }

  /** Takes no input from the browser: `sesion_ref` comes from the presession (R4). */
  @Post('challenge')
  async loginChallenge(@Req() req: Request, @Res() res: Response): Promise<void> {
    const presid = readCookie(req.get('cookie'), PRESESSION_COOKIE);
    const presession = presid ? await this.sessions.getPresession(presid) : null;
    if (!presession) {
      res.set('Set-Cookie', expiredCookie(PRESESSION_COOKIE));
      res.status(401).json({ error: 'no_autenticado' });
      return;
    }
    if (presession.siguienteFactor !== 'FACE') {
      throw new ForbiddenException();
    }
    let result: ChallengeResult;
    try {
      const context = await this.context(res, stateOf('FACE'), {
        sub: presession.usuarioRef,
        roles: [],
      });
      result = await this.login.client.loginChallenge(context, presession.sesionRef);
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
    }
    sendChallenge(res, result);
  }

  /** CSRF and session validity are checked before this runs (csrf.middleware). */
  @Post('enroll/challenge')
  async enrolChallenge(@Req() req: Request, @Res() res: Response): Promise<void> {
    const record = await this.enrolmentSession(req, res);
    if (!record) {
      return;
    }
    let result: ChallengeResult;
    try {
      const context = await this.enrolmentContext(res, record);
      result = await this.login.client.enrolChallenge(context, record.sesionRef);
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
    }
    sendChallenge(res, result);
  }

  @Post('verify')
  async verify(@Req() req: Request, @Res() res: Response): Promise<void> {
    // Checked before the body was read (face-presession.guard).
    const { presid, presession } = res.locals.faceLogin as FaceLogin;
    const capture = await parseCapture(req.body, req.get('content-type'));
    let result: FaceVerifyResult;
    try {
      const context = await this.context(res, stateOf('FACE'), {
        sub: presession.usuarioRef,
        roles: [],
      });
      const form = toAuthSvcForm(capture, presession.sesionRef, clientIp(req));
      result = await this.login.client.verifyFace(context, form);
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
    }
    if (result.status === 'rejected') {
      if (result.retryAfter) {
        res.set('Retry-After', result.retryAfter);
      }
      res.status(result.code).json({
        error: REJECTIONS[result.code],
        ...(result.totp && { siguiente_factor: 'TOTP' }),
      });
      return;
    }
    await completeLogin(this.login, this.sessions, res, {
      presid,
      presession,
      asercion: result.asercion,
      factor: 'face',
    });
  }

  /** CSRF and session validity are checked before this runs (csrf.middleware). */
  @Post('enroll')
  async enroll(@Req() req: Request, @Res() res: Response): Promise<void> {
    const record = await this.enrolmentSession(req, res);
    if (!record) {
      return;
    }
    const capture = await parseCapture(req.body, req.get('content-type'));
    let result: FaceEnrollResult;
    try {
      const context = await this.enrolmentContext(res, record);
      const form = toAuthSvcForm(capture, record.sesionRef, clientIp(req));
      result = await this.login.client.enrollFace(context, form);
    } catch {
      throw failed(this.login.writeLog, res, 'auth_svc_failed');
    }
    if (result.status === 'rejected') {
      res.status(result.code).json({ error: REJECTIONS[result.code] });
      return;
    }
    // SES-018: the first face turns the pending session into an active one.
    if (record.estado === 'PENDIENTE_ENROLAMIENTO') {
      const sid = readCookie(req.get('cookie'), SESSION_COOKIE) as string;
      const newSid = await this.sessions.completeEnrolment(sid);
      if (!newSid) {
        res.set('Set-Cookie', expiredCookie(SESSION_COOKIE));
        res.status(401).json({ error: 'no_autenticado' });
        return;
      }
      res.set('Set-Cookie', sessionCookie(newSid));
    }
    res.status(201).set('Cache-Control', 'no-store').json({ resultado: 'ENROLADO' });
  }
}
