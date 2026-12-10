import { Pool } from 'pg';
import type { DbConfig } from './config';

const TIMEOUT_MS = 2000;

export interface DatabasePing {
  ping(): Promise<void>;
}

export interface Database extends DatabasePing {
  close(): Promise<void>;
}

export function createDatabase(config: DbConfig): Database {
  // Short timeouts: /health must answer 503 instead of hanging.
  const pool = new Pool({
    ...config,
    connectionTimeoutMillis: TIMEOUT_MS,
    query_timeout: TIMEOUT_MS,
  });
  // Without a listener, a dropped idle connection would crash the process. The next query
  // opens a new one, and /health reports the failure if it cannot.
  pool.on('error', () => undefined);
  return {
    ping: async () => {
      await pool.query('SELECT 1');
    },
    close: () => pool.end(),
  };
}
