import { Controller, Get, Inject, Req, Res, UnauthorizedException } from '@nestjs/common';
import type { Request, Response } from 'express';
import { readCookie, SESSION_COOKIE } from './cookies';
import { SessionService } from './session.service';

@Controller('bff/session')
export class SessionController {
  constructor(@Inject(SessionService) private readonly sessions: SessionService) {}

  /** Shape defined by `Sesion` in contracts/openapi/bff-auth.yaml. */
  @Get()
  async read(@Req() request: Request, @Res() response: Response): Promise<void> {
    const sid = readCookie(request.get('cookie'), SESSION_COOKIE);
    const live = sid ? await this.sessions.touch(sid) : null;
    if (!live) {
      throw new UnauthorizedException();
    }
    const { record } = live;
    response.set('Cache-Control', 'no-store').json({
      perfil: { usuarioId: record.usuarioId, nombre: record.nombre },
      roles: record.roles,
      csrfToken: record.csrfSecret,
      estado: record.estado,
      expiraInactividadEn: live.expiraInactividadEn.toISOString(),
      expiraAbsolutaEn: live.expiraAbsolutaEn.toISOString(),
    });
  }
}
