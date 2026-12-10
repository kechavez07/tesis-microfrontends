import { createServer, type IncomingHttpHeaders, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';

export interface Recorded {
  method: string;
  path: string;
  headers: IncomingHttpHeaders;
  body: unknown;
}

export type Reply = { status: number; body?: unknown };
type Handler = (request: Recorded) => Reply;

/** A real HTTP server standing in for `auth-svc`: records every call it receives. */
export class FakeAuthSvc {
  readonly requests: Recorded[] = [];
  private readonly handlers = new Map<string, Handler>();
  private server?: Server;
  url = '';

  /** `route` is `"<METHOD> <path>"`, e.g. `POST /password`. */
  on(route: string, handler: Handler | Reply): void {
    this.handlers.set(route, typeof handler === 'function' ? handler : () => handler);
  }

  async start(): Promise<void> {
    this.server = createServer((req, res) => {
      const chunks: Buffer[] = [];
      req.on('data', (chunk: Buffer) => chunks.push(chunk));
      req.on('end', () => {
        const raw = Buffer.concat(chunks).toString('utf8');
        const recorded: Recorded = {
          method: req.method ?? '',
          path: req.url ?? '',
          headers: req.headers,
          body: raw ? (JSON.parse(raw) as unknown) : undefined,
        };
        this.requests.push(recorded);
        const handler = this.handlers.get(`${recorded.method} ${recorded.path}`);
        const reply = handler ? handler(recorded) : { status: 500, body: { error: 'unhandled' } };
        res.writeHead(reply.status, { 'Content-Type': 'application/json' });
        res.end(reply.body === undefined ? undefined : JSON.stringify(reply.body));
      });
    });
    await new Promise<void>((resolve) => this.server?.listen(0, '127.0.0.1', resolve));
    this.url = `http://127.0.0.1:${(this.server?.address() as AddressInfo).port}`;
  }

  async stop(): Promise<void> {
    await new Promise<void>((resolve) => this.server?.close(() => resolve()));
  }

  calls(route: string): Recorded[] {
    return this.requests.filter((r) => `${r.method} ${r.path}` === route);
  }
}
