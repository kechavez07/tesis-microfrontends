import { spawnSync } from 'node:child_process';
import type { APIRequestContext, PlaywrightWorkerArgs } from '@playwright/test';

// Container logs and the sensitive values a test sent or received, to check the first never carry
// the second (PLT-010). Nothing here may print a value or a log line.

type Playwright = PlaywrightWorkerArgs['playwright'];

/** Sensitive values seen by the test, by kind. Kept in memory only. */
export type Seen = Map<string, Set<string>>;

const KINDS: Record<string, string> = {
  password: 'contraseña',
  password_actual: 'contraseña',
  password_nueva: 'contraseña',
  passwordTemporal: 'contraseña temporal',
  codigo: 'código TOTP',
  csrfToken: 'token CSRF',
  'x-csrf-token': 'token CSRF',
  nonce: 'nonce',
};

function remember(seen: Seen, kind: string, value: string) {
  if (!value) return;
  seen.set(kind, (seen.get(kind) ?? new Set()).add(value));
}

function collect(seen: Seen, node: unknown) {
  if (!node || typeof node !== 'object') return;
  for (const [key, value] of Object.entries(node)) {
    if (typeof value !== 'string') collect(seen, value);
    else if (key === 'otpauth_uri') {
      remember(seen, 'secreto TOTP', new URL(value).searchParams.get('secret') ?? '');
    } else if (KINDS[key]) remember(seen, KINDS[key], value);
  }
}

async function collectForm(seen: Seen, form: FormData) {
  remember(seen, 'nonce', String(form.get('nonce') ?? ''));
  for (const frame of form.getAll('frames')) {
    const base64 = Buffer.from(await (frame as Blob).arrayBuffer()).toString('base64');
    // The start is enough: it finds the frame whole or cut short by a logger.
    remember(seen, 'fotograma en base64', base64.slice(0, 64));
  }
}

function record(api: APIRequestContext, seen: Seen) {
  for (const method of ['get', 'post'] as const) {
    const send = api[method].bind(api);
    api[method] = async (url, options) => {
      collect(seen, options?.data);
      collect(seen, options?.headers);
      if (options?.multipart instanceof FormData) await collectForm(seen, options.multipart);
      const response = await send(url, options);
      collect(seen, await response.json().catch(() => undefined));
      for (const cookie of (await api.storageState()).cookies) {
        remember(seen, `cookie ${cookie.name}`, cookie.value);
      }
      return response;
    };
  }
  return api;
}

/** A `playwright` whose API clients record into `seen`, so the session helpers can be reused. */
export const recording = (playwright: Playwright, seen: Seen) =>
  ({
    request: {
      newContext: async (options: Parameters<Playwright['request']['newContext']>[0]) =>
        record(await playwright.request.newContext(options), seen),
    },
  }) as unknown as Playwright;

// The job `aceptacion` keeps the project name of the base compose file.
const PROJECT = process.env.COMPOSE_PROJECT_NAME || 'plataforma';

export const SERVICES = [
  'edge-proxy', 'static-shell', 'static-sso', 'static-academico', 'static-biblioteca',
  'mf-admin-next', 'bff', 'session-store', 'auth-svc', 'bio-svc', 'admin-svc', 'academico-svc',
  'biblioteca-svc', 'biblioteca-web',
  'auth-db', 'bio-db', 'admin-db', 'academico-db', 'biblioteca-db',
];

/** Output of a `docker compose` command on the project. Any failure fails the test. */
function compose(...args: string[]) {
  const run = spawnSync('docker', ['compose', '-p', PROJECT, ...args], {
    encoding: 'utf8',
    maxBuffer: 512 * 1024 * 1024,
  });
  if (run.status !== 0) {
    // The output is left out on purpose: it may be the logs themselves.
    throw new Error(`docker compose ${args[0]} failed for project ${PROJECT} (${run.status})`);
  }
  // `logs` replays the stderr of the containers on stderr: both count.
  return `${run.stdout}\n${run.stderr}`;
}

const logLines = (service: string) =>
  compose('logs', '--no-color', '--no-log-prefix', service).split('\n').filter(Boolean);

/** The log lines of every service. A missing container fails: it would pass as clean. */
export function readLogs(): Map<string, string[]> {
  const running = compose('ps', '--all', '--services').split('\n');
  const missing = SERVICES.filter((service) => !running.includes(service));
  if (missing.length) throw new Error(`no container in ${PROJECT} for: ${missing.join(', ')}`);
  return new Map(SERVICES.map((service) => [service, logLines(service)]));
}

const PATTERNS: [string, RegExp][] = [
  ['JWT', /eyJ[\w-]{5,}\.eyJ[\w-]{5,}\./],
  ['cookie de sesión (__Host-sid o __Host-presid)', /__Host-(pre)?sid/i],
  // Caddy writes REDACTED in place of the value.
  ['cabecera Authorization', /authorization["']?\s*[:=]\s*\[?["']?(?!REDACTED)\w|bearer\s+[\w.-]{16,}/i],
  ['bloque largo en base64', /[A-Za-z0-9+/_-]{100,}/],
  ['imagen JPEG', /\/9j\/[A-Za-z0-9+/]{16,}|JFIF/],
  ['vector numérico (embedding)', /(-?\d+\.\d+(e-?\d+)?,\s*){16,}/],
];

const contains = (line: string, kind: string, value: string) =>
  // Six digits also appear inside timestamps and ids: a TOTP code only counts as a whole word.
  kind === 'código TOTP'
    ? new RegExp(`(?<![0-9A-Za-z.])${value}(?![0-9A-Za-z])`).test(line)
    : line.includes(value);

/** `service: kind of data` for every leak. Never the value nor the line. */
export function findLeaks(logs: Map<string, string[]>, seen: Seen): string[] {
  const leaks = new Set<string>();
  for (const [service, lines] of logs) {
    for (const line of lines) {
      for (const [kind, pattern] of PATTERNS) {
        if (pattern.test(line)) leaks.add(`${service}: ${kind}`);
      }
      for (const [kind, values] of seen) {
        if ([...values].some((value) => contains(line, kind, value))) {
          leaks.add(`${service}: ${kind}`);
        }
      }
    }
  }
  return [...leaks].sort();
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function parse(line: string): { correlation_id?: unknown; path?: unknown } {
  try {
    return JSON.parse(line) ?? {};
  } catch {
    return {};
  }
}

/** Lines of `service` without a correlation id, counted so that none is printed. */
export const uncorrelated = (lines: string[]) =>
  lines.filter((line) => !UUID.test(String(parse(line).correlation_id))).length;

/** Correlation ids of the requests to `path` in the bff log. */
export const correlationIds = (path: string) =>
  readLogs()
    .get('bff')!
    .map(parse)
    .filter((entry) => entry.path === path)
    .map((entry) => String(entry.correlation_id));

/** The services whose log carries `id`. */
export const servicesWith = (logs: Map<string, string[]>, id: string) =>
  [...logs]
    .filter(([, lines]) => lines.some((line) => parse(line).correlation_id === id))
    .map(([service]) => service);
