import {
  BadGatewayException,
  BadRequestException,
  Controller,
  ForbiddenException,
  Inject,
  NotFoundException,
  Param,
  PayloadTooLargeException,
  Post,
  Req,
  Res,
  UnauthorizedException,
} from '@nestjs/common';
import type { Request, Response } from 'express';
import type { WriteLog } from '../logging';
import { readCookie, SESSION_COOKIE } from '../session/cookies';
import { hashOf, SessionService } from '../session/session.service';
import type { Audience, InternalTokenIssuer } from '../tokens/internal-token.issuer';
import { type Operation, sendOperation } from './domain.client';
import { type createOperationValidator, type ModuleName, MODULES } from './operation.validator';
import { exceedsSizeLimits } from './size.limits';

export const GRAPHQL_RUNTIME = Symbol('GRAPHQL_RUNTIME');

export interface GraphqlDependencies {
  /** Base URL of each domain service on `net-app`, without a trailing slash. */
  services: Record<ModuleName, string>;
  /** Never in production (TOK-014). */
  introspection: boolean;
}

export interface GraphqlRuntime {
  services: Record<ModuleName, string>;
  isValid: ReturnType<typeof createOperationValidator>;
  issuer: InternalTokenIssuer;
  writeLog: WriteLog;
}

const AUDIENCES: Record<ModuleName, Audience> = {
  admin: 'admin-svc',
  academico: 'academico-svc',
  biblioteca: 'biblioteca-svc',
};

const REJECTED = {
  errors: [{ message: 'Solicitud no válida', extensions: { code: 'BAD_USER_INPUT' } }],
};

const isModule = (name: string): name is ModuleName =>
  (MODULES as readonly string[]).includes(name);

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

/** Keeps only the three GraphQL fields; anything else the browser sent is dropped (TOK-015). */
function operationOf(body: unknown): Operation {
  if (!isRecord(body)) {
    throw new BadRequestException();
  }
  const { query, variables, operationName } = body;
  if (
    typeof query !== 'string' ||
    !(variables === undefined || variables === null || isRecord(variables)) ||
    !(operationName === undefined || operationName === null || typeof operationName === 'string')
  ) {
    throw new BadRequestException();
  }
  return {
    query,
    variables: variables ?? undefined,
    operationName: operationName ?? undefined,
  };
}

function isGraphqlResponse(body: string): boolean {
  try {
    const parsed: unknown = JSON.parse(body);
    return isRecord(parsed) && ('data' in parsed || 'errors' in parsed);
  } catch {
    return false;
  }
}

/** One endpoint per module, with no composition between them (ADR-0011). */
@Controller('graphql')
export class GraphqlController {
  constructor(
    @Inject(GRAPHQL_RUNTIME) private readonly graphql: GraphqlRuntime,
    @Inject(SessionService) private readonly sessions: SessionService,
  ) {}

  /** Origin, Content-Type, session and CSRF are checked before this runs (csrf.middleware). */
  @Post(':modulo')
  async forward(
    @Param('modulo') module: string,
    @Req() req: Request,
    @Res() res: Response,
  ): Promise<void> {
    const sid = readCookie(req.get('cookie'), SESSION_COOKIE);
    const session = sid ? await this.sessions.peek(sid) : null;
    if (!sid || !session) {
      throw new UnauthorizedException();
    }
    // A pending session is still valid, so 403 and not 401 (bff-auth.yaml, SES-015).
    if (session.estado !== 'ACTIVA') {
      throw new ForbiddenException();
    }
    if (!isModule(module)) {
      throw new NotFoundException();
    }
    const operation = operationOf(req.body);
    res.set('Cache-Control', 'no-store');
    // Before any token is issued or any service is called.
    if (exceedsSizeLimits(operation)) {
      this.log(res, 'warn', 'graphql_string_too_long', module);
      throw new PayloadTooLargeException();
    }
    if (!this.graphql.isValid(module, operation.query, operation.operationName)) {
      this.log(res, 'warn', 'graphql_operation_rejected', module);
      res.status(200).json(REJECTED);
      return;
    }
    const audience = AUDIENCES[module];
    const token = await this.graphql.issuer.issue(session.estado, audience, {
      sub: session.usuarioId,
      roles: session.roles,
      amr: session.amr,
      // admin-svc needs it to exchange the token (ADR-0020).
      sid: audience === 'admin-svc' ? hashOf(sid) : undefined,
    });
    let reply;
    try {
      reply = await sendOperation(
        this.graphql.services[module],
        token,
        String(res.locals.correlationId),
        operation,
      );
    } catch {
      this.log(res, 'error', 'domain_service_unreachable', module);
      throw new BadGatewayException();
    }
    if (reply.status !== 200 || !isGraphqlResponse(reply.body)) {
      const event = reply.status === 401 ? 'internal_token_rejected' : 'domain_service_failed';
      this.log(res, 'error', event, module);
      throw new BadGatewayException();
    }
    res.status(200).type('application/json').send(reply.body);
  }

  /** Event, module and correlation only: never queries, variables or tokens (R11). */
  private log(res: Response, level: 'warn' | 'error', event: string, module: ModuleName): void {
    this.graphql.writeLog(
      JSON.stringify({
        time: new Date().toISOString(),
        level,
        event,
        module,
        correlation_id: res.locals.correlationId,
      }),
    );
  }
}
