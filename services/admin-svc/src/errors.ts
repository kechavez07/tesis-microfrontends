import { type ArgumentsHost, Catch, type ExceptionFilter, HttpException } from '@nestjs/common';
import type { Response } from 'express';

/** Generic client errors (R14): the body depends only on the status code. */
@Catch()
export class GenericExceptionFilter implements ExceptionFilter {
  catch(exception: unknown, host: ArgumentsHost): void {
    // Resolver errors are answered by Apollo's formatError, not as HTTP.
    if (host.getType() !== 'http') {
      throw exception;
    }
    const response = host.switchToHttp().getResponse<Response>();
    const status = exception instanceof HttpException ? exception.getStatus() : 500;
    let error = 'solicitud_invalida';
    if (status === 404) error = 'no_encontrado';
    if (status >= 500) error = 'error_interno';
    response.status(status).json({ error });
  }
}
