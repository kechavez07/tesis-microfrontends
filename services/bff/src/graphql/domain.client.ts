import { request as httpRequest } from 'node:http';
import { request as httpsRequest } from 'node:https';

const TIMEOUT_MS = 5000;

export interface Operation {
  query: string;
  variables?: Record<string, unknown>;
  operationName?: string;
}

export interface DomainReply {
  status: number;
  body: string;
}

/**
 * Sends an operation to a domain service. It uses `node:http` instead of `fetch` because
 * `fetch` adds headers of its own, and only the three below may be sent (TOK-015).
 * It follows no redirects and never retries (TOK-011).
 */
export function sendOperation(
  baseUrl: string,
  token: string,
  requestId: string,
  operation: Operation,
): Promise<DomainReply> {
  const url = new URL('/graphql', baseUrl);
  const payload = JSON.stringify(operation);
  const send = url.protocol === 'https:' ? httpsRequest : httpRequest;
  return new Promise((resolve, reject) => {
    const outgoing = send(
      url,
      {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'X-Request-Id': requestId,
          'Content-Type': 'application/json',
          'Content-Length': Buffer.byteLength(payload),
        },
        signal: AbortSignal.timeout(TIMEOUT_MS),
      },
      (incoming) => {
        const chunks: Buffer[] = [];
        incoming.on('data', (chunk: Buffer) => chunks.push(chunk));
        incoming.on('error', reject);
        incoming.on('end', () =>
          resolve({
            status: incoming.statusCode ?? 0,
            body: Buffer.concat(chunks).toString('utf8'),
          }),
        );
      },
    );
    outgoing.on('error', reject);
    outgoing.end(payload);
  });
}
