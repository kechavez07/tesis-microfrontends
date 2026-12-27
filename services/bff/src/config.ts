import { createPrivateKey, createPublicKey, type KeyObject } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { isIP } from 'node:net';

export interface Config {
  appOrigin: string;
  jwtSigningKey: KeyObject;
  authAssertionPublicKey: KeyObject;
  /** Base URL of `auth-svc` on `net-app`, without a trailing slash. */
  authSvcUrl: string;
  /** IPs and CIDRs of the proxies whose `X-Forwarded-For` is believed. Empty: none. */
  trustedProxies: string[];
  redis: { host: string; port: number; password: string };
  /** Base URLs of the domain GraphQL services on `net-app`. */
  domainServices: { admin: string; academico: string; biblioteca: string };
  graphqlIntrospection: boolean;
}

/** Its message names the offending variable and never includes a value (R11). */
export class ConfigError extends Error {}

function required(env: NodeJS.ProcessEnv, name: string): string {
  const value = env[name]?.trim();
  if (!value) {
    throw new ConfigError(`${name} is required`);
  }
  return value;
}

function secret(env: NodeJS.ProcessEnv, name: string): string {
  const path = required(env, name);
  let content: string;
  try {
    content = readFileSync(path, 'utf8').trim();
  } catch {
    throw new ConfigError(`${name} points to a file that cannot be read`);
  }
  if (!content) {
    throw new ConfigError(`${name} points to an empty file`);
  }
  return content;
}

function p256Key(env: NodeJS.ProcessEnv, name: string, type: 'private' | 'public'): KeyObject {
  const pem = secret(env, name);
  const invalid = new ConfigError(`${name} must be a P-256 ${type} key in PEM format`);
  // createPublicKey would silently derive a public key from a private one.
  if (type === 'public' && pem.includes('PRIVATE KEY')) {
    throw invalid;
  }
  let key: KeyObject;
  try {
    key = type === 'private' ? createPrivateKey(pem) : createPublicKey(pem);
  } catch {
    throw invalid;
  }
  if (key.asymmetricKeyType !== 'ec' || key.asymmetricKeyDetails?.namedCurve !== 'prime256v1') {
    throw invalid;
  }
  return key;
}

function port(env: NodeJS.ProcessEnv, name: string): number {
  const value = required(env, name);
  const parsed = Number(value);
  if (!/^\d+$/.test(value) || parsed < 1 || parsed > 65535) {
    throw new ConfigError(`${name} must be a port number`);
  }
  return parsed;
}

/** R2: compared verbatim with the Origin header, so it must already be in canonical form. */
function httpsOrigin(env: NodeJS.ProcessEnv, name: string): string {
  const value = required(env, name);
  const invalid = new ConfigError(`${name} must be an exact https origin, without a path`);
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    throw invalid;
  }
  if (url.protocol !== 'https:' || url.origin !== value || value.includes('*')) {
    throw invalid;
  }
  return value;
}

function internalUrl(env: NodeJS.ProcessEnv, name: string): string {
  const value = required(env, name);
  const invalid = new ConfigError(`${name} must be an http(s) URL without a path`);
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    throw invalid;
  }
  if (
    !['http:', 'https:'].includes(url.protocol) ||
    url.pathname !== '/' ||
    url.search ||
    url.hash
  ) {
    throw invalid;
  }
  return url.origin;
}

/**
 * IPs and CIDRs of the `edge-proxy` (its address changes in Docker, so a subnet is allowed).
 * A prefix of 0 is refused: trusting every peer would let any client forge its own IP.
 */
function proxyList(env: NodeJS.ProcessEnv, name: string): string[] {
  const raw = env[name]?.trim();
  if (!raw) {
    return [];
  }
  const invalid = new ConfigError(`${name} must be a comma-separated list of IPs or CIDRs`);
  return raw.split(',').map((item) => {
    const entry = item.trim();
    const [address, prefix, ...rest] = entry.split('/');
    const version = isIP(address);
    const max = version === 4 ? 32 : 128;
    if (!version || rest.length > 0) {
      throw invalid;
    }
    if (
      prefix !== undefined &&
      (!/^\d+$/.test(prefix) || Number(prefix) < 1 || Number(prefix) > max)
    ) {
      throw invalid;
    }
    return entry;
  });
}

/** The compose service names are the default; they are addresses, not secrets. */
function serviceUrl(env: NodeJS.ProcessEnv, name: string, fallback: string): string {
  return internalUrl({ [name]: env[name]?.trim() || fallback }, name);
}

/** Off unless asked for, and always off in production (R15, TOK-014). */
function introspection(env: NodeJS.ProcessEnv, name: string): boolean {
  const value = env[name]?.trim() || 'false';
  if (value !== 'true' && value !== 'false') {
    throw new ConfigError(`${name} must be true or false`);
  }
  return value === 'true' && env.NODE_ENV !== 'production';
}

export function loadConfig(env: NodeJS.ProcessEnv): Config {
  return {
    appOrigin: httpsOrigin(env, 'APP_ORIGIN'),
    jwtSigningKey: p256Key(env, 'JWT_SIGNING_KEY_FILE', 'private'),
    authAssertionPublicKey: p256Key(env, 'AUTH_ASSERTION_PUBLIC_KEY_FILE', 'public'),
    authSvcUrl: internalUrl(env, 'AUTH_SVC_URL'),
    trustedProxies: proxyList(env, 'TRUSTED_PROXIES'),
    domainServices: {
      admin: serviceUrl(env, 'ADMIN_SVC_URL', 'http://admin-svc:3000'),
      academico: serviceUrl(env, 'ACADEMICO_SVC_URL', 'http://academico-svc:8080'),
      biblioteca: serviceUrl(env, 'BIBLIOTECA_SVC_URL', 'http://biblioteca-web:8080'),
    },
    graphqlIntrospection: introspection(env, 'GRAPHQL_INTROSPECTION'),
    redis: {
      host: required(env, 'REDIS_HOST'),
      port: port(env, 'REDIS_PORT'),
      password: secret(env, 'REDIS_PASSWORD_FILE'),
    },
  };
}
