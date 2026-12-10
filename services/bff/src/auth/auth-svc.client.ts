export interface CallContext {
  /** Internal token with `aud=auth-svc`, already issued for this call. */
  token: string;
  requestId: string;
}

export type PasswordResult =
  | {
      status: 'ok';
      usuarioRef: string;
      sesionRef: string;
      siguienteFactor: 'FACE' | 'TOTP' | 'CAMBIO_PASSWORD' | 'CONFIGURAR_TOTP';
    }
  | { status: 'denied' };

export type TotpResult =
  { status: 'ok'; asercion: string } | { status: 'denied'; presesionTerminada: boolean };

export interface Profile {
  usuarioId: string;
  nombre: string;
  enrolamientoRequerido: boolean;
}

/** Anything the contract does not describe: the caller answers a generic 502. */
export class AuthSvcError extends Error {}

const TIMEOUT_MS = 5000;
const FACTORS = ['FACE', 'TOTP', 'CAMBIO_PASSWORD', 'CONFIGURAR_TOTP'] as const;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

/** HTTP client of `contracts/openapi/auth-svc.yaml`. It never logs or returns bodies it does not parse. */
export class AuthSvcClient {
  constructor(
    readonly baseUrl: string,
    readonly fetchImpl: typeof fetch = fetch,
  ) {}

  async verifyPassword(
    context: CallContext,
    input: { email: string; password: string; ip: string },
  ): Promise<PasswordResult> {
    const { status, body } = await this.call(context, 'POST', '/password', input);
    if (status === 401) {
      return { status: 'denied' };
    }
    if (
      status === 200 &&
      isRecord(body) &&
      typeof body.usuario_ref === 'string' &&
      typeof body.sesion_ref === 'string' &&
      FACTORS.includes(body.siguiente_factor as (typeof FACTORS)[number])
    ) {
      return {
        status: 'ok',
        usuarioRef: body.usuario_ref,
        sesionRef: body.sesion_ref,
        siguienteFactor: body.siguiente_factor as (typeof FACTORS)[number],
      };
    }
    throw new AuthSvcError();
  }

  async verifyTotp(
    context: CallContext,
    input: { sesionRef: string; codigo: string; ip: string },
  ): Promise<TotpResult> {
    const { status, body } = await this.call(context, 'POST', '/totp', {
      sesion_ref: input.sesionRef,
      codigo: input.codigo,
      ip: input.ip,
    });
    if (status === 401) {
      return {
        status: 'denied',
        presesionTerminada: isRecord(body) && body.presesion_terminada === true,
      };
    }
    if (status === 200 && isRecord(body) && typeof body.asercion === 'string') {
      return { status: 'ok', asercion: body.asercion };
    }
    throw new AuthSvcError();
  }

  async profile(context: CallContext): Promise<Profile> {
    const { status, body } = await this.call(context, 'GET', '/perfil');
    if (
      status === 200 &&
      isRecord(body) &&
      typeof body.usuario_id === 'string' &&
      typeof body.nombre === 'string' &&
      typeof body.enrolamiento_requerido === 'boolean'
    ) {
      return {
        usuarioId: body.usuario_id,
        nombre: body.nombre,
        enrolamientoRequerido: body.enrolamiento_requerido,
      };
    }
    throw new AuthSvcError();
  }

  async revokeSession(context: CallContext, input: { sesionRef: string }): Promise<void> {
    const { status } = await this.call(
      context,
      'POST',
      `/sesiones/${encodeURIComponent(input.sesionRef)}/revocacion`,
      { motivo: 'LOGOUT' },
    );
    if (status !== 204) {
      throw new AuthSvcError();
    }
  }

  private async call(
    { token, requestId }: CallContext,
    method: 'GET' | 'POST',
    path: string,
    body?: unknown,
  ): Promise<{ status: number; body: unknown }> {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${token}`,
      'X-Request-Id': requestId,
    };
    if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
    }
    try {
      const response = await this.fetchImpl(`${this.baseUrl}${path}`, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        redirect: 'error',
        signal: AbortSignal.timeout(TIMEOUT_MS),
      });
      const text = await response.text();
      let parsed: unknown;
      try {
        parsed = text ? JSON.parse(text) : undefined;
      } catch {
        parsed = undefined;
      }
      return { status: response.status, body: parsed };
    } catch {
      // The cause may carry the URL or headers: never propagate it (R11).
      throw new AuthSvcError();
    }
  }
}
