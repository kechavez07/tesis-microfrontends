import { isRecord, readJson, send, UpstreamError } from './internal-http';

/** contracts/openapi/bff-interno.yaml: both calls carry the received `aud=admin-svc` token. */
export class BffClient {
  constructor(private readonly baseUrl: string) {}

  /** A token `aud=auth-svc` with `act.sub=admin-svc` (ADR-0020). */
  async exchange(token: string, requestId: string): Promise<string> {
    const response = await send(this.baseUrl, '/internal/token/intercambio', {
      method: 'POST',
      token,
      requestId,
      body: { aud: 'auth-svc' },
    });
    const body: unknown = response.status === 200 ? await readJson(response) : undefined;
    if (!isRecord(body) || typeof body.token !== 'string') {
      throw new UpstreamError(`token exchange answered ${response.status}`);
    }
    return body.token;
  }

  async revokeSessions(token: string, requestId: string, userId: string): Promise<void> {
    const response = await send(this.baseUrl, '/internal/sesiones/revocacion', {
      method: 'POST',
      token,
      requestId,
      body: { usuario_id: userId },
    });
    if (response.status !== 204) {
      throw new UpstreamError(`session revocation answered ${response.status}`);
    }
  }
}
