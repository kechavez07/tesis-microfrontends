const TIMEOUT_MS = 5000;

/** An unexpected answer from a neighbour. Its message never carries the body (R11). */
export class UpstreamError extends Error {}

export interface InternalRequest {
  method: 'GET' | 'POST' | 'PUT';
  token: string;
  requestId: string;
  body?: unknown;
}

/** One attempt, no redirects: a failure is reported and the administrator repeats it (ADM-007). */
export function send(baseUrl: string, path: string, request: InternalRequest): Promise<Response> {
  const { method, token, requestId, body } = request;
  return fetch(new URL(path, baseUrl), {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      'X-Request-Id': requestId,
      ...(body !== undefined && { 'Content-Type': 'application/json' }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
    redirect: 'error',
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
}

/**
 * Parses here instead of `response.json()`: under Jest that error comes from another realm and
 * loses its class in the log.
 */
export async function readJson(response: Response): Promise<unknown> {
  return JSON.parse(await response.text()) as unknown;
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
