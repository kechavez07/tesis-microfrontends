import { readFileSync } from 'node:fs';

export interface DbConfig {
  host: string;
  port: number;
  database: string;
  user: string;
  password: string;
}

export interface Config {
  db: DbConfig;
  /** Base URL of the bff: JWKS and internal API. */
  bffUrl: string;
  authSvcUrl: string;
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

function port(env: NodeJS.ProcessEnv, name: string): number {
  const value = required(env, name);
  const parsed = Number(value);
  if (!/^\d+$/.test(value) || parsed < 1 || parsed > 65535) {
    throw new ConfigError(`${name} must be a port number`);
  }
  return parsed;
}

/** The password comes from a file (R12). Only the CI test container passes it in clear. */
function dbPassword(env: NodeJS.ProcessEnv): string {
  if (env.NODE_ENV === 'test' && env.DB_PASSWORD_FILE === undefined && env.DB_PASSWORD) {
    return env.DB_PASSWORD;
  }
  return secret(env, 'DB_PASSWORD_FILE');
}

/** All that `admin-migrate` needs. */
export function loadDbConfig(env: NodeJS.ProcessEnv): DbConfig {
  return {
    host: required(env, 'DB_HOST'),
    port: port(env, 'DB_PORT'),
    database: required(env, 'DB_NAME'),
    user: required(env, 'DB_USER'),
    password: dbPassword(env),
  };
}

export function loadConfig(env: NodeJS.ProcessEnv): Config {
  return {
    db: loadDbConfig(env),
    bffUrl: required(env, 'BFF_URL'),
    authSvcUrl: required(env, 'AUTH_SVC_URL'),
  };
}
