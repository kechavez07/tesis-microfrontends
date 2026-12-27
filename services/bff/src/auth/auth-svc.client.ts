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

export interface FaceContext extends CallContext {
  /** Internal token with `aud=bio-svc`, which auth-svc forwards untouched. */
  bioToken: string;
}

export type FaceVerifyResult =
  | { status: 'ok'; asercion: string }
  | { status: 'rejected'; code: 401 | 403 | 409 | 429; totp?: boolean; retryAfter?: string };

export type FaceEnrollResult = { status: 'ok' } | { status: 'rejected'; code: 403 | 409 | 422 };

/** `Reto` of auth-svc.yaml: these four fields and nothing else reach the browser. */
export interface Challenge {
  challenge_id: string;
  nonce: string;
  instruccion: string;
  expira_en: string;
}

export type ChallengeResult =
  | { status: 'ok'; challenge: Challenge }
  | { status: 'rejected'; code: 403 | 429 | 503; retryAfter?: string };

export type PasswordChangeResult =
  | { status: 'ok'; siguienteFactor: 'CONFIGURAR_TOTP' | 'TOTP' }
  | { status: 'rejected'; code: 400 | 401 | 403; presesionTerminada: boolean };

export type TotpSetupResult =
  | { status: 'ok'; otpauthUri: string }
  | { status: 'rejected'; code: 401 | 403; presesionTerminada: boolean };

export interface Conditions {
  version: string;
  texto: string;
}

export type ConsentResult = { status: 'ok' } | { status: 'rejected'; code: 400 | 401 | 403 };

const TIMEOUT_MS = 5000;
// Face inference is far slower than the other calls.
const FACE_TIMEOUT_MS = 30_000;
const FACTORS = ['FACE', 'TOTP', 'CAMBIO_PASSWORD', 'CONFIGURAR_TOTP'] as const;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

const isTerminated = (body: unknown): boolean =>
  isRecord(body) && body.presesion_terminada === true;

/** Only the delta-seconds form of `Retry-After` is passed on. */
const secondsOf = (retryAfter: string | null): string | undefined =>
  retryAfter !== null && /^[0-9]+$/.test(retryAfter) ? retryAfter : undefined;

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

  /** First login: replaces the temporary password (AUT-016..018). */
  async changePassword(
    context: CallContext,
    input: { sesionRef: string; passwordActual: string; passwordNueva: string; ip: string },
  ): Promise<PasswordChangeResult> {
    const { status, body } = await this.call(context, 'POST', '/password/cambio', {
      sesion_ref: input.sesionRef,
      password_actual: input.passwordActual,
      password_nueva: input.passwordNueva,
      ip: input.ip,
    });
    if (
      status === 200 &&
      isRecord(body) &&
      ['CONFIGURAR_TOTP', 'TOTP'].includes(String(body.siguiente_factor))
    ) {
      return { status: 'ok', siguienteFactor: body.siguiente_factor as 'CONFIGURAR_TOTP' | 'TOTP' };
    }
    if (status === 400 || status === 401 || status === 403) {
      return { status: 'rejected', code: status, presesionTerminada: isTerminated(body) };
    }
    throw new AuthSvcError();
  }

  /** Provisional TOTP secret (AUT-020). The URI is returned, never logged. */
  async setupTotp(context: CallContext, sesionRef: string): Promise<TotpSetupResult> {
    const { status, body } = await this.call(context, 'POST', '/totp/configuracion', {
      sesion_ref: sesionRef,
    });
    if (
      status === 200 &&
      isRecord(body) &&
      typeof body.otpauth_uri === 'string' &&
      body.otpauth_uri.startsWith('otpauth://totp/')
    ) {
      return { status: 'ok', otpauthUri: body.otpauth_uri };
    }
    if (status === 401 || status === 403) {
      return { status: 'rejected', code: status, presesionTerminada: isTerminated(body) };
    }
    throw new AuthSvcError();
  }

  /** First TOTP code: activates the factor and answers the assertion (AUT-021, AUT-022). */
  async confirmTotp(
    context: CallContext,
    input: { sesionRef: string; codigo: string; ip: string },
  ): Promise<TotpResult> {
    const { status, body } = await this.call(context, 'POST', '/totp/configuracion/confirmacion', {
      sesion_ref: input.sesionRef,
      codigo: input.codigo,
      ip: input.ip,
    });
    if (status === 401) {
      return { status: 'denied', presesionTerminada: isTerminated(body) };
    }
    if (status === 200 && isRecord(body) && typeof body.asercion === 'string') {
      return { status: 'ok', asercion: body.asercion };
    }
    throw new AuthSvcError();
  }

  /** Current text of the biometric consent (D10). */
  async conditions(context: CallContext): Promise<Conditions | { status: 'rejected' }> {
    const { status, body } = await this.call(context, 'GET', '/condiciones/vigente');
    if (
      status === 200 &&
      isRecord(body) &&
      typeof body.version === 'string' &&
      typeof body.texto === 'string'
    ) {
      return { version: body.version, texto: body.texto };
    }
    if (status === 401 || status === 403) {
      return { status: 'rejected' };
    }
    throw new AuthSvcError();
  }

  async acceptConditions(
    context: CallContext,
    input: { sesionRef: string; version: string; ip: string },
  ): Promise<ConsentResult> {
    const { status } = await this.call(context, 'POST', '/consentimiento', {
      sesion_ref: input.sesionRef,
      version: input.version,
      ip: input.ip,
    });
    if (status === 204) {
      return { status: 'ok' };
    }
    if (status === 400 || status === 401 || status === 403) {
      return { status: 'rejected', code: status };
    }
    throw new AuthSvcError();
  }

  /** Revokes the consent and every session of the user in auth-db (BIO-025, BIO-026). */
  async revokeConsent(
    context: FaceContext,
    input: { sesionRef: string; ip: string },
  ): Promise<ConsentResult> {
    const { status } = await this.callFace(
      context,
      '/consentimiento/revocacion',
      { sesion_ref: input.sesionRef, ip: input.ip },
      TIMEOUT_MS,
    );
    if (status === 204) {
      return { status: 'ok' };
    }
    if (status === 401 || status === 403) {
      return { status: 'rejected', code: status };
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

  async verifyFace(context: FaceContext, form: FormData): Promise<FaceVerifyResult> {
    const { status, body, retryAfter } = await this.callFace(context, '/face/verify', form);
    if (status === 200 && isRecord(body) && typeof body.asercion === 'string') {
      return { status: 'ok', asercion: body.asercion };
    }
    // A 401 is also how a refused token looks: only the documented body is a failed check.
    if (status === 401 && isRecord(body) && body.error === 'verificacion_no_superada') {
      return { status: 'rejected', code: 401, totp: body.siguiente_factor === 'TOTP' };
    }
    if (status === 403 || status === 409) {
      return { status: 'rejected', code: status };
    }
    if (status === 429) {
      return { status: 'rejected', code: 429, retryAfter: secondsOf(retryAfter) };
    }
    throw new AuthSvcError();
  }

  async enrollFace(context: FaceContext, form: FormData): Promise<FaceEnrollResult> {
    const { status, body } = await this.callFace(context, '/face/enroll', form);
    if (status === 201 && isRecord(body) && body.resultado === 'ENROLADO') {
      return { status: 'ok' };
    }
    if (status === 403 || status === 409 || status === 422) {
      return { status: 'rejected', code: status };
    }
    throw new AuthSvcError();
  }

  /** Liveness challenge of the login (BIO-001). */
  async loginChallenge(context: FaceContext, sesionRef: string): Promise<ChallengeResult> {
    const reply = await this.askChallenge(context, '/face/challenge', sesionRef);
    if (reply.status === 429) {
      return { status: 'rejected', code: 429, retryAfter: secondsOf(reply.retryAfter) };
    }
    return this.challengeOf(reply);
  }

  /** Liveness challenge of the enrolment (BIO-019). */
  async enrolChallenge(context: FaceContext, sesionRef: string): Promise<ChallengeResult> {
    const reply = await this.askChallenge(context, '/face/enroll/challenge', sesionRef);
    // A template deletion is still pending (BIO-026).
    if (reply.status === 503) {
      return { status: 'rejected', code: 503 };
    }
    return this.challengeOf(reply);
  }

  private challengeOf({ status, body }: { status: number; body: unknown }): ChallengeResult {
    if (status === 403) {
      return { status: 'rejected', code: 403 };
    }
    if (
      status === 201 &&
      isRecord(body) &&
      typeof body.challenge_id === 'string' &&
      typeof body.nonce === 'string' &&
      typeof body.instruccion === 'string' &&
      typeof body.expira_en === 'string'
    ) {
      const { challenge_id, nonce, instruccion, expira_en } = body;
      return { status: 'ok', challenge: { challenge_id, nonce, instruccion, expira_en } };
    }
    throw new AuthSvcError();
  }

  private askChallenge(context: FaceContext, path: string, sesionRef: string) {
    return this.callFace(context, path, { sesion_ref: sesionRef }, TIMEOUT_MS);
  }

  private callFace(
    { bioToken, ...context }: FaceContext,
    path: string,
    body: unknown,
    timeoutMs = FACE_TIMEOUT_MS,
  ) {
    return this.call(context, 'POST', path, body, { 'X-Token-Bio': bioToken }, timeoutMs);
  }

  private async call(
    { token, requestId }: CallContext,
    method: 'GET' | 'POST',
    path: string,
    body?: unknown,
    extraHeaders: Record<string, string> = {},
    timeoutMs = TIMEOUT_MS,
  ): Promise<{ status: number; body: unknown; retryAfter: string | null }> {
    const headers: Record<string, string> = {
      Authorization: `Bearer ${token}`,
      'X-Request-Id': requestId,
      ...extraHeaders,
    };
    // `fetch` writes the multipart header itself, with its boundary.
    const isForm = body instanceof FormData;
    if (body !== undefined && !isForm) {
      headers['Content-Type'] = 'application/json';
    }
    try {
      const response = await this.fetchImpl(`${this.baseUrl}${path}`, {
        method,
        headers,
        body: isForm ? body : body === undefined ? undefined : JSON.stringify(body),
        redirect: 'error',
        signal: AbortSignal.timeout(timeoutMs),
      });
      const text = await response.text();
      let parsed: unknown;
      try {
        parsed = text ? JSON.parse(text) : undefined;
      } catch {
        parsed = undefined;
      }
      return {
        status: response.status,
        body: parsed,
        retryAfter: response.headers.get('retry-after'),
      };
    } catch {
      // The cause may carry the URL or headers: never propagate it (R11).
      throw new AuthSvcError();
    }
  }
}
