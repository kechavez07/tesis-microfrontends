import { RedisAssertionReplayStore } from './auth/redis-assertion-replay.store';
import { createApp } from './app';
import { type Config, ConfigError, loadConfig } from './config';
import { createRedis } from './redis';
import { RedisSessionRepository } from './session/redis-session.repository';

const PORT = 3000;

const writeLog = (line: string): void => {
  process.stdout.write(`${line}\n`);
};

const logError = (message: string): void => {
  writeLog(JSON.stringify({ time: new Date().toISOString(), level: 'error', message }));
};

async function main(): Promise<void> {
  // Configuration is validated before opening the port (R12).
  const config: Config = loadConfig(process.env);
  const redis = createRedis(config.redis);
  const app = await createApp({
    redis,
    sessions: new RedisSessionRepository(redis),
    appOrigin: config.appOrigin,
    login: {
      authSvcUrl: config.authSvcUrl,
      internalSigningKey: config.jwtSigningKey,
      assertionPublicKey: config.authAssertionPublicKey,
      assertionReplay: new RedisAssertionReplayStore(redis),
      trustedProxies: config.trustedProxies,
    },
    graphql: { services: config.domainServices, introspection: config.graphqlIntrospection },
    writeLog,
  });
  process.once('SIGTERM', () => {
    void app.close().finally(() => redis.disconnect());
  });
  await app.listen(PORT, '0.0.0.0');
}

main().catch((error: unknown) => {
  // Only configuration errors have a message known to be free of secrets (R11).
  logError(error instanceof ConfigError ? error.message : 'startup failed');
  process.exit(1);
});
