import { type ArgumentsHost, Catch, type ExceptionFilter, HttpException } from '@nestjs/common';
import type { Response } from 'express';

const CODES: Record<number, string> = {
  401: 'no_autenticado',
  403: 'prohibido',
  404: 'no_encontrado',
  413: 'carga_demasiado_grande',
};

/** Generic client errors (R14): the body depends only on the status code. */
@Catch()
export class GenericExceptionFilter implements ExceptionFilter {
  catch(exception: unknown, host: ArgumentsHost): void {
    const response = host.switchToHttp().getResponse<Response>();
    const status = exception instanceof HttpException ? exception.getStatus() : 500;
    const error = status >= 500 ? 'error_interno' : (CODES[status] ?? 'solicitud_invalida');
    response.status(status).json({ error });
  }
}
