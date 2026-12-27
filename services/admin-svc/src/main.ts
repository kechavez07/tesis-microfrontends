import { createApp } from './app';
import { ConfigError, loadConfig } from './config';
import { createDatabase } from './database';
import { logEvent, writeStdout } from './logging';

const PORT = 3000;

async function main(): Promise<void> {
  // Configuration is validated before opening the port (R12). Migrations never run here (R13).
  const config = loadConfig(process.env);
  const database = createDatabase(config.db);
  const { bffUrl, authSvcUrl } = config;
  const app = await createApp({ database, writeLog: writeStdout, bffUrl, authSvcUrl });
  process.once('SIGTERM', () => {
    void app.close().finally(() => database.close());
  });
  await app.listen(PORT, '0.0.0.0');
}

main().catch((error: unknown) => {
  // Only configuration errors have a message known to be free of secrets (R11).
  logEvent('error', error instanceof ConfigError ? error.message : 'startup failed');
  process.exit(1);
});
