import {
  BadRequestException,
  Body,
  Controller,
  ForbiddenException,
  Headers,
  HttpCode,
  Inject,
  Post,
  Res,
  ServiceUnavailableException,
  UnauthorizedException,
} from '@nestjs/common';
import type { Response } from 'express';
import type { JWTPayload } from 'jose';
import type { WriteLog } from '../logging';
import { SessionService } from '../session/session.service';
import { InternalTokenIssuer } from './internal-token.issuer';
import type { Role } from '../session/session.repository';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

/** Only the listed keys, nothing else (`additionalProperties: false`). */
const hasOnly = (body: unknown, key: string): body is Record<string, unknown> =>
  isRecord(body) && Object.keys(body).length === 1 && key in body;

export const INTERNAL_LOG = Symbol('INTERNAL_LOG');

/**
 * contracts/openapi/bff-interno.yaml. Internal network only (`edge-proxy` answers 404 to
 * `/internal/*`). Checks, in order and failing closed: token (401), body (400), admin and
 * live session (403). No response says which check failed (R14).
 */
@Controller('internal')
export class InternalController {
  constructor(
    @Inject(InternalTokenIssuer) private readonly issuer: InternalTokenIssuer,
    @Inject(SessionService) private readonly sessions: SessionService,
    @Inject(INTERNAL_LOG) private readonly writeLog: WriteLog,
  ) {}

  @Post('token/intercambio')
  @HttpCode(200)
  async exchange(
    @Headers('authorization') authorization: string | undefined,
    @Body() body: unknown,
    @Res({ passthrough: true }) res: Response,
  ): Promise<{ token: string }> {
    const received = await this.authenticate(authorization);
    if (!hasOnly(body, 'aud') || typeof body.aud !== 'string') {
      throw new BadRequestException();
    }
    await this.requireAdmin(received, res, 'exchange_rejected');
    if (body.aud !== 'auth-svc') {
      this.reject(res, 'exchange_rejected');
    }
    res.set('Cache-Control', 'no-store');
    return {
      token: await this.issuer.issue('ACTIVA', 'auth-svc', {
        sub: received.sub as string,
        roles: received.roles as Role[],
        amr: received.amr as string[] | undefined,
        sid: received.sid as string,
        act: { sub: 'admin-svc' },
        notAfter: received.exp,
      }),
    };
  }

  @Post('sesiones/revocacion')
  @HttpCode(204)
  async revoke(
    @Headers('authorization') authorization: string | undefined,
    @Body() body: unknown,
    @Res({ passthrough: true }) res: Response,
  ): Promise<void> {
    const received = await this.authenticate(authorization);
    if (
      !hasOnly(body, 'usuario_id') ||
      typeof body.usuario_id !== 'string' ||
      !UUID.test(body.usuario_id)
    ) {
      throw new BadRequestException();
    }
    await this.requireAdmin(received, res, 'revocation_rejected');
    try {
      await this.sessions.revokeUser(body.usuario_id);
    } catch {
      this.log(res, 'error', 'session_store_unavailable');
      throw new ServiceUnavailableException();
    }
  }

  /** Steps 1-6 of the token contract with `aud=admin-svc`; anything else is 401. */
  private async authenticate(authorization: string | undefined): Promise<JWTPayload> {
    const token = /^Bearer (\S+)$/.exec(authorization ?? '')?.[1];
    if (!token) {
      throw new UnauthorizedException();
    }
    try {
      return await this.issuer.verify(token, 'admin-svc');
    } catch {
      throw new UnauthorizedException();
    }
  }

  /** `ADMIN` in `roles` and a live `ACTIVA` session of the same user behind `sid`. */
  private async requireAdmin(token: JWTPayload, res: Response, event: string): Promise<void> {
    const { sub, roles, sid } = token;
    if (!Array.isArray(roles) || !roles.includes('ADMIN') || typeof sid !== 'string' || !sub) {
      this.reject(res, event);
    }
    let session;
    try {
      session = await this.sessions.findByHash(sid as string);
    } catch {
      this.log(res, 'error', 'session_store_unavailable');
      throw new ServiceUnavailableException();
    }
    if (!session || session.estado !== 'ACTIVA' || session.usuarioId !== sub) {
      this.reject(res, event);
    }
  }

  private reject(res: Response, event: string): never {
    this.log(res, 'warn', event);
    throw new ForbiddenException();
  }

  /** Event and correlation only: never the token or the body (R11). */
  private log(res: Response, level: 'warn' | 'error', event: string): void {
    this.writeLog(
      JSON.stringify({
        time: new Date().toISOString(),
        level,
        event,
        correlation_id: res.locals.correlationId,
      }),
    );
  }
}
