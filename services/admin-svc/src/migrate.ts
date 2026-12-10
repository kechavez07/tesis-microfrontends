import { join } from 'node:path';
import { ConfigError, loadConfig } from './config';
import { logEvent } from './logging';

const silent = (): void => undefined;

/** Entry point of the `admin-migrate` container: `node dist/migrate.js` (R13). */
async function migrate(): Promise<void> {
  const { db } = loadConfig(process.env);
  // node-pg-migrate is ESM-only.
  const { runner } = await import('node-pg-migrate');
  const applied = await runner({
    databaseUrl: db,
    dir: join(__dirname, '..', 'migrations'),
    direction: 'up',
    migrationsTable: 'pgmigrations',
    // Its plain-text output would break the JSON log format (R11).
    logger: { debug: silent, info: silent, warn: silent, error: silent },
  });
  logEvent('info', `migrations applied: ${applied.length}`);
}

migrate().catch((error: unknown) => {
  // A PostgreSQL error code is safe to log; its message may quote SQL or settings.
  const code = (error as { code?: unknown }).code;
  const detail = typeof code === 'string' ? ` (${code})` : '';
  logEvent('error', error instanceof ConfigError ? error.message : `migration failed${detail}`);
  process.exit(1);
});
