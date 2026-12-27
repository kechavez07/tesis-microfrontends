import { type ArgumentsHost, Catch, type ExceptionFilter, HttpException } from '@nestjs/common';
import type { Response } from 'express';

const CODES: Record<number, string> = {
  401: 'no_autenticado',
  403: 'prohibido',
  404: 'no_encontrado',
  413: 'carga_demasiado_grande',
  503: 'servicio_no_disponible',
};

/** body-parser errors are not `HttpException`s; `expose` marks the ones the client caused. */
function parserStatus(exception: unknown): number | undefined {
  const { status, expose } = (exception ?? {}) as { status?: unknown; expose?: unknown };
  return expose === true && typeof status === 'number' && status >= 400 && status < 500
    ? status
    : undefined;
}

/** Generic client errors (R14): the body depends only on the status code. */
@Catch()
export class GenericExceptionFilter implements ExceptionFilter {
  catch(exception: unknown, host: ArgumentsHost): void {
    const response = host.switchToHttp().getResponse<Response>();
    const status =
      exception instanceof HttpException ? exception.getStatus() : (parserStatus(exception) ?? 500);
    const error = CODES[status] ?? (status >= 500 ? 'error_interno' : 'solicitud_invalida');
    response.status(status).json({ error });
  }
}
