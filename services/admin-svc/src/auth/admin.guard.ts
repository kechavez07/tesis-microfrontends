import { type CanActivate, type ExecutionContext, Injectable } from '@nestjs/common';
import { GqlExecutionContext } from '@nestjs/graphql';
import { DomainError } from '../graphql/catalog';
import type { GqlContext } from '../graphql/context';
import type { Caller } from './token.middleware';

/** Every operation requires ADMIN, before anything else is called (R4, ADM-002). */
@Injectable()
export class AdminGuard implements CanActivate {
  canActivate(context: ExecutionContext): boolean {
    const { res } = GqlExecutionContext.create(context).getContext<GqlContext>();
    const caller = res.locals.caller as Caller | undefined;
    if (!caller?.roles.includes('ADMIN')) {
      throw new DomainError('FORBIDDEN');
    }
    return true;
  }
}
