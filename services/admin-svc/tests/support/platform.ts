import { randomUUID } from 'node:crypto';
import { createServer, type IncomingMessage, type Server, type ServerResponse } from 'node:http';
import type { AddressInfo } from 'node:net';
import type { NestExpressApplication } from '@nestjs/platform-express';
import { exportJWK, generateKeyPair, SignJWT } from 'jose';
import request from 'supertest';
import { createApp } from '../../src/app';

export const ADMIN_ID = '00000000-0000-4000-8000-000000000001';
export const USER_ID = '00000000-0000-4000-8000-000000000203';
export const REQUEST_ID = '7f1c0a52-0000-4000-8000-000000000001';
export const TEMPORARY_PASSWORD = 'fictitious-temporary-password';
export const KID = 'test-key';

export const authUser = (overrides: Record<string, unknown> = {}) => ({
  id: USER_ID,
  email: 'estudiante.segundo.b@universidad.test',
  nombre_completo: 'Estudiante Segundo B',
  rol: 'ESTUDIANTE',
  estado: 'ACTIVO',
  creado_en: '2026-12-01T10:00:00Z',
  ...overrides,
});

export interface Call {
  method: string;
  path: string;
  authorization?: string;
  requestId?: string;
  body: unknown;
}

export interface Reply {
  status: number;
  body?: unknown;
  /** Sent as is, to simulate a broken answer. */
  raw?: string;
  headers?: Record<string, string>;
}

interface Fake {
  url: string;
  calls: Call[];
  server: Server;
}

async function fake(handle: (call: Call) => Reply): Promise<Fake> {
  const calls: Call[] = [];
  const server = createServer((req: IncomingMessage, res: ServerResponse) => {
    const chunks: Buffer[] = [];
    req.on('data', (chunk: Buffer) => chunks.push(chunk));
    req.on('end', () => {
      const text = Buffer.concat(chunks).toString('utf8');
      const call: Call = {
        method: req.method ?? '',
        path: req.url ?? '',
        authorization: req.headers.authorization,
        requestId: req.headers['x-request-id'] as string | undefined,
        body: text ? (JSON.parse(text) as unknown) : undefined,
      };
      calls.push(call);
      const { status, body, raw, headers } = handle(call);
      res.writeHead(status, { 'Content-Type': 'application/json', ...headers });
      res.end(raw ?? (body === undefined ? undefined : JSON.stringify(body)));
    });
  });
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address() as AddressInfo;
  return { url: `http://127.0.0.1:${port}`, calls, server };
}

/**
 * admin-svc running against HTTP doubles of the `bff` internal API and of `auth-svc`,
 * following contracts/openapi/bff-interno.yaml and auth-svc.yaml.
 */
export async function startPlatform() {
  const keys = await generateKeyPair('ES256');
  const jwk = { ...(await exportJWK(keys.publicKey)), kid: KID, alg: 'ES256', use: 'sig' };

  /** Each test may replace these to change what the doubles answer. */
  const replies: { auth: (call: Call) => Reply; revocation: () => Reply; order: string[] } = {
    auth: () => ({ status: 200, body: { elementos: [authUser()], total: 1 } }),
    revocation: () => ({ status: 204 }),
    order: [],
  };

  const bff = await fake((call) => {
    if (call.path === '/internal/jwks.json') return { status: 200, body: { keys: [jwk] } };
    if (call.path === '/internal/token/intercambio') {
      return { status: 200, body: { token: 'exchanged-token' } };
    }
    if (call.path === '/internal/sesiones/revocacion') {
      replies.order.push('bff:revocation');
      return replies.revocation();
    }
    return { status: 404 };
  });
  const auth = await fake((call) => {
    replies.order.push(`auth-svc:${call.method}`);
    return replies.auth(call);
  });

  const lines: string[] = [];
  // A variable, not a literal: the scaffold's AppDependencies does not list the URLs yet.
  const dependencies = {
    database: { ping: () => Promise.resolve() },
    writeLog: (line: string) => void lines.push(line),
    bffUrl: bff.url,
    authSvcUrl: auth.url,
  };
  const app: NestExpressApplication = await createApp(dependencies);

  const token = (roles: string[] = ['ADMIN']) =>
    new SignJWT({ roles, amr: ['pwd', 'face'], sid: 'session-hash' })
      .setProtectedHeader({ alg: 'ES256', typ: 'at+jwt', kid: KID })
      .setIssuer('https://bff.internal')
      .setSubject(ADMIN_ID)
      .setAudience('admin-svc')
      .setIssuedAt()
      .setExpirationTime('300s')
      .setJti(randomUUID())
      .sign(keys.privateKey);

  const graphql = (
    bearer: string | undefined,
    query: string,
    variables?: Record<string, unknown>,
  ) => {
    const post = request(app.getHttpServer()).post('/graphql').set('X-Request-Id', REQUEST_ID);
    if (bearer) post.set('Authorization', `Bearer ${bearer}`);
    return post.send({ query, variables });
  };

  const broken = (bearer: string, payload: string) =>
    request(app.getHttpServer())
      .post('/graphql')
      .set('Authorization', `Bearer ${bearer}`)
      .set('Content-Type', 'application/json')
      .send(payload);

  const close = async () => {
    await app.close();
    bff.server.close();
    auth.server.close();
  };

  return { bff, auth, keys, replies, lines, token, graphql, broken, close };
}

export type Platform = Awaited<ReturnType<typeof startPlatform>>;
