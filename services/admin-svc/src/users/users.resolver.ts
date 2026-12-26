import { Inject, UseGuards } from '@nestjs/common';
import { Args, Context, Mutation, Query, Resolver } from '@nestjs/graphql';
import { AdminGuard } from '../auth/admin.guard';
import type { Caller } from '../auth/token.middleware';
import { DomainError } from '../graphql/catalog';
import type { GqlContext } from '../graphql/context';
import { AuthSvcClient, type NuevoUsuario } from './auth-svc.client';
import { BffClient } from './bff.client';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const EMAIL = /^[^\s@]+@[^\s@]+$/;

function check(valid: boolean): void {
  if (!valid) {
    throw new DomainError('BAD_USER_INPUT');
  }
}

/** Length in characters, as JSON Schema `maxLength` counts it. */
const length = (value: string): number => [...value].length;

function session({ res }: GqlContext) {
  const { token } = res.locals.caller as Caller;
  return { token, requestId: res.locals.correlationId as string };
}

@Resolver()
@UseGuards(AdminGuard)
export class UsersResolver {
  constructor(
    @Inject(AuthSvcClient) private readonly auth: AuthSvcClient,
    @Inject(BffClient) private readonly bff: BffClient,
  ) {}

  @Query('usuarios')
  async usuarios(
    @Args('limite') limite: number | null,
    @Args('desplazamiento') desplazamiento: number | null,
    @Context() context: GqlContext,
  ) {
    const limit = limite ?? 20;
    const offset = desplazamiento ?? 0;
    check(limit >= 1 && limit <= 100 && offset >= 0);
    const { token, requestId } = session(context);
    const exchanged = await this.bff.exchange(token, requestId);
    return this.auth.list(exchanged, requestId, limit, offset);
  }

  @Mutation('crearUsuario')
  async crearUsuario(@Args('entrada') entrada: NuevoUsuario, @Context() context: GqlContext) {
    const { email, nombreCompleto } = entrada;
    check(EMAIL.test(email) && length(email) <= 254);
    check(length(nombreCompleto) >= 1 && length(nombreCompleto) <= 150);
    const { token, requestId } = session(context);
    const exchanged = await this.bff.exchange(token, requestId);
    return this.auth.create(exchanged, requestId, entrada);
  }

  /** auth-svc first, then the sessions in the bff (ADR-0020). */
  @Mutation('cambiarRol')
  async cambiarRol(
    @Args('usuarioId') userId: string,
    @Args('rol') rol: string,
    @Context() context: GqlContext,
  ) {
    // It goes into a URL path: nothing but a UUID gets through.
    check(UUID.test(userId));
    const { token, requestId } = session(context);
    const exchanged = await this.bff.exchange(token, requestId);
    const { usuario, rolCambiado } = await this.auth.changeRole(exchanged, requestId, userId, rol);
    if (rolCambiado) {
      await this.bff.revokeSessions(token, requestId, userId);
    }
    return usuario;
  }

  @Mutation('desactivarUsuario')
  async desactivarUsuario(@Args('usuarioId') userId: string, @Context() context: GqlContext) {
    check(UUID.test(userId));
    const { token, requestId } = session(context);
    const exchanged = await this.bff.exchange(token, requestId);
    const usuario = await this.auth.deactivate(exchanged, requestId, userId);
    // Also when the user was already suspended: it completes a revocation that failed (ADM-007).
    await this.bff.revokeSessions(token, requestId, userId);
    return usuario;
  }
}
